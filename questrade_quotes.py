#!/usr/bin/env python3
"""Questrade Level-1 quote bridge shared by NorthSentinel CA Only and Pro.

Only Canadian live quote fields are overlaid; historical candles and analytical
fields continue to come from the existing data providers.
"""
from __future__ import annotations
import argparse
import json
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse
import requests
from cryptography.fernet import Fernet, InvalidToken

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / ".questrade" / "token_state.enc"
LOGIN_URL = "https://login.questrade.com/oauth2/token"
_TIMEOUT = (5, 12)
_CLIENT = None
_QUOTES = {}


def _fernet():
    key = os.environ.get("QUESTRADE_TOKEN_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("QUESTRADE_TOKEN_ENCRYPTION_KEY absent")
    return Fernet(key.encode("ascii"))


def _read_state():
    if not STATE_PATH.exists():
        return None
    raw = STATE_PATH.read_bytes()
    try:
        return json.loads(_fernet().decrypt(raw).decode("utf-8"))
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError("État Questrade chiffré illisible; arrêt sécurisé") from exc


def _write_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    encrypted = _fernet().encrypt(json.dumps(state, separators=(",", ":")).encode("utf-8"))
    fd, tmp = tempfile.mkstemp(prefix="token_state_", dir=str(STATE_PATH.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(encrypted)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, STATE_PATH)
        try:
            os.chmod(STATE_PATH, 0o600)
        except OSError:
            pass
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class QuestradeClient:
    def __init__(self):
        self.session = requests.Session()
        self.state = _read_state()
        if self.state is None:
            initial = os.environ.get("QUESTRADE_REFRESH_TOKEN", "").strip()
            if not initial:
                raise RuntimeError("QUESTRADE_REFRESH_TOKEN absent et aucun état chiffré")
            self.state = {"refresh_token": initial}
        self._ensure_access_token()

    def _refresh(self):
        refresh_token = self.state.get("refresh_token")
        if not refresh_token:
            raise RuntimeError("Refresh token Questrade absent")
        response = requests.post(
            LOGIN_URL,
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        required = ("access_token", "refresh_token", "api_server", "expires_in")
        if any(not payload.get(k) for k in required):
            raise RuntimeError("Réponse OAuth Questrade incomplète")
        api_server = str(payload["api_server"]).rstrip("/")
        # Questrade examples differ: some responses include /v1, others do not.
        if not api_server.endswith("/v1"):
            api_server += "/v1"
        parsed = urlparse(api_server)
        if parsed.scheme != "https" or not parsed.netloc:
            raise RuntimeError("api_server Questrade invalide")
        self.state = {
            "access_token": payload["access_token"],
            "refresh_token": payload["refresh_token"],
            "api_server": api_server,
            "expires_at": time.time() + int(payload["expires_in"]),
        }
        # Save rotated single-use token immediately, before any market-data call.
        _write_state(self.state)

    def _ensure_access_token(self):
        if not self.state.get("access_token") or float(self.state.get("expires_at", 0)) <= time.time() + 90:
            self._refresh()

    def request(self, path, params=None, retry_auth=True):
        self._ensure_access_token()
        url = self.state["api_server"].rstrip("/") + "/" + path.lstrip("/")
        response = self.session.get(
            url, params=params,
            headers={"Authorization": "Bearer " + self.state["access_token"]},
            timeout=_TIMEOUT,
        )
        if response.status_code == 401 and retry_auth:
            self._refresh()
            return self.request(path, params=params, retry_auth=False)
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            # Include actionable HTTP diagnostics, but never expose OAuth credentials.
            detail = (response.text or "").strip().replace("\n", " ")
            detail = re.sub(
                r'(?i)("?(?:access_token|refresh_token|token|authorization)"?\s*[:=]\s*")[^"]+("?)',
                r'\1[REDACTED]\2', detail
            )
            detail = re.sub(r"(?i)Bearer\s+[^\s\"']+", "Bearer [REDACTED]", detail)
            if len(detail) > 500:
                detail = detail[:500] + "…"
            endpoint = urlparse(response.url).path
            query = urlparse(response.url).query
            message = (
                f"Questrade HTTP {response.status_code} sur {endpoint}"
                + (f"?{query}" if query else "")
                + (f" — {detail}" if detail else "")
            )
            raise RuntimeError(message) from exc
        return response.json()

    def symbols(self, tickers):
        names = list(dict.fromkeys(t.upper() for t in tickers))
        found = {}
        # Questrade supports comma-separated symbol names in GET /symbols.
        for start in range(0, len(names), 40):
            batch = names[start:start + 40]
            payload = self.request("symbols", params={"names": ",".join(batch)})
            rows = payload.get("symbols", payload.get("symbol", [])) or []
            for row in rows:
                sym = str(row.get("symbol", "")).upper()
                if sym:
                    found[sym] = row
        missing = [t for t in names if t not in found]
        for ticker in missing:
            prefix = ticker.split(".", 1)[0]
            try:
                payload = self.request("symbols/search", params={"prefix": prefix})
                rows = payload.get("symbols", payload.get("symbol", [])) or []
            except Exception as exc:
                print(
                    f"   ⚠️ Questrade recherche symbole {ticker} échouée: {exc}",
                    flush=True,
                )
                continue
            suffix = ticker.rsplit(".", 1)[-1] if "." in ticker else ""
            exchange_pref = {"TO": "TSX", "V": "TSXV", "NE": "NEO", "CN": "CSE"}.get(suffix)
            candidates = []
            for row in rows:
                if str(row.get("currency", "")).upper() != "CAD" or not row.get("isQuotable", False):
                    continue
                sym = str(row.get("symbol", "")).upper()
                exch = str(row.get("listingExchange", "")).upper()
                if sym == ticker:
                    candidates = [row]
                    break
                if exchange_pref and exch == exchange_pref and sym.split(".", 1)[0] == prefix:
                    candidates.append(row)
            if not candidates:
                # A few Canadian listings have Yahoo suffixes that differ from
                # Questrade's exchange suffix (e.g. NEO). Accept only a unique
                # CAD candidate for that exact root; never choose a US twin.
                candidates = [row for row in rows
                              if str(row.get("currency", "")).upper() == "CAD"
                              and row.get("isQuotable", False)
                              and str(row.get("symbol", "")).upper().split(".", 1)[0] == prefix]
            if len(candidates) == 1:
                found[str(candidates[0]["symbol"]).upper()] = candidates[0]
        return found

    def quotes(self, tickers):
        if not tickers:
            return {}
        symbol_rows = self.symbols(tickers)
        by_id = {}
        for requested in tickers:
            ticker = requested.upper()
            row = symbol_rows.get(ticker)
            if row is None:
                # Only use a uniquely resolved CAD symbol, never an ambiguous US twin.
                prefix = ticker.split(".", 1)[0]
                matches = [v for k, v in symbol_rows.items() if k.split(".", 1)[0] == prefix
                           and str(v.get("currency", "")).upper() == "CAD"]
                if len(matches) == 1:
                    row = matches[0]
            if row and row.get("symbolId") is not None:
                by_id[int(row["symbolId"])] = (ticker, row)
        result = {}
        ids = list(by_id)
        for start in range(0, len(ids), 100):
            payload = self.request("markets/quotes", params={"ids": ",".join(map(str, ids[start:start + 100]))})
            for quote in payload.get("quotes", []) or []:
                symbol = str(quote.get("symbol", "")).upper()
                # Match by resolved Questrade symbol ID to requested Yahoo symbol.
                sid = quote.get("symbolId")
                pair = by_id.get(int(sid)) if sid is not None else None
                if not pair:
                    continue
                requested, symrow = pair
                delay = quote.get("delay")
                if delay not in (False, 0):
                    print(f"   ⚠️ Questrade {requested}: cote différée (delay={delay}); repli source actuelle", flush=True)
                    continue
                if quote.get("isHalted"):
                    print(f"   ⚠️ Questrade {requested}: titre suspendu; repli source actuelle", flush=True)
                    continue
                if str(symrow.get("currency", "")).upper() != "CAD":
                    continue
                last = quote.get("lastTradePrice")
                bid, ask = quote.get("bidPrice"), quote.get("askPrice")
                price = last if isinstance(last, (int, float)) and last > 0 else None
                if price is None and bid and ask and bid > 0 and ask > 0:
                    price = (float(bid) + float(ask)) / 2.0
                if price is None:
                    continue
                q = dict(quote)
                q["_questrade_price"] = float(price)
                q["_questrade_symbol"] = symbol
                result[requested] = q
        return result


def _client():
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = QuestradeClient()
    return _CLIENT


def bootstrap():
    global _CLIENT
    if not os.environ.get("QUESTRADE_REFRESH_TOKEN") and not STATE_PATH.exists():
        print("ℹ️ Questrade désactivé: secret initial absent", flush=True)
        return False
    _CLIENT = QuestradeClient()
    print("✅ Questrade OAuth prêt; état du refresh token chiffré et sauvegardé.", flush=True)
    return True


def prefetch_quotes(tickers):
    global _QUOTES
    if not os.environ.get("QUESTRADE_REFRESH_TOKEN") and not STATE_PATH.exists():
        return {}
    ca = [t for t in dict.fromkeys(tickers) if isinstance(t, str) and t.upper().endswith((".TO", ".V", ".NE", ".CN"))]
    if not ca:
        return {}
    try:
        fresh = _client().quotes(ca)
        _QUOTES.update(fresh)
        print(f"📡 Questrade: {len(fresh)}/{len(ca)} cotations CA Level 1 utilisables (non différées).", flush=True)
    except Exception as exc:
        print(f"⚠️ Questrade indisponible; repli sur les sources de cotation existantes. Détail: {exc}", flush=True)
    return _QUOTES


def get_quote(ticker, refresh=False):
    ticker = str(ticker).upper()
    if refresh:
        prefetch_quotes([ticker])
    return _QUOTES.get(ticker)


def apply_questrade_quote(ticker, info):
    """Return an info copy with Questrade Level 1 fields overlaid when valid."""
    quote = get_quote(ticker)
    if not quote:
        return info
    out = dict(info or {})
    price = quote.get("_questrade_price")
    out["currentPrice"] = price
    out["regularMarketPrice"] = price
    out["bid"] = quote.get("bidPrice") or out.get("bid")
    out["ask"] = quote.get("askPrice") or out.get("ask")
    if quote.get("volume") is not None:
        out["volume"] = quote["volume"]
    trade_time = quote.get("lastTradeTime")
    if trade_time:
        try:
            from datetime import datetime
            out["regularMarketTime"] = int(datetime.fromisoformat(trade_time.replace("Z", "+00:00")).timestamp())
        except Exception:
            pass
    out["_questrade_source"] = True
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bootstrap", action="store_true")
    args = parser.parse_args()
    if args.bootstrap:
        bootstrap()

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Questrade Level-1 quote bridge shared by NorthSentinel CA Only and Pro.

Only Canadian live quote fields are overlaid; historical candles and analytical
fields continue to come from the existing data providers.

This version adds safe, consistent diagnostics for OAuth, HTTP, symbol
resolution, and unusable quote responses. It preserves the existing fallback
behavior and does not change either scanner's trading logic.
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

_SENSITIVE_KEYS = {
    "access_token",
    "refresh_token",
    "token",
    "authorization",
    "client_secret",
    "password",
}


def _redact_text(value, limit=700):
    """Redact common credential forms before anything reaches workflow logs."""
    text = str(value or "").strip()

    # JSON/form-style key/value pairs, including unquoted keys.
    for key in _SENSITIVE_KEYS:
        text = re.sub(
            rf'(?i)(["\']?{re.escape(key)}["\']?\s*[:=]\s*["\']?)[^"\'&,\s}}]+',
            r'\1[REDACTED]',
            text,
        )

    # Authorization header and bearer token forms.
    text = re.sub(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(Basic\s+)[A-Za-z0-9+/=]+", r"\1[REDACTED]", text)

    # Also redact any exact token values held in process state/environment.
    known_secrets = [
        os.environ.get("QUESTRADE_REFRESH_TOKEN", "").strip(),
        os.environ.get("QUESTRADE_TOKEN_ENCRYPTION_KEY", "").strip(),
    ]
    if isinstance(_CLIENT, QuestradeClient):
        known_secrets.extend([
            str(_CLIENT.state.get("access_token", "") or ""),
            str(_CLIENT.state.get("refresh_token", "") or ""),
        ])
    for secret in known_secrets:
        if len(secret) >= 8:
            text = text.replace(secret, "[REDACTED]")

    text = text.replace("\r", " ").replace("\n", " ")
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def _response_detail(response):
    """Return a concise, credential-safe description of a Questrade response."""
    raw = response.text or ""
    code = None
    message = None

    try:
        payload = response.json()
        if isinstance(payload, dict):
            code = payload.get("code")
            message = payload.get("message") or payload.get("error_description")
    except (ValueError, requests.exceptions.JSONDecodeError):
        payload = None

    pieces = []
    if code is not None:
        pieces.append(f"code={_redact_text(code, 100)}")
    if message:
        pieces.append(f"message={_redact_text(message, 300)}")

    # Include a short sanitized body as well, including for non-JSON responses.
    body = _redact_text(raw, 500)
    if body and body not in pieces:
        pieces.append(f"body={body}")

    return " | ".join(pieces)


def _http_error_message(response, service):
    parsed = urlparse(response.url)
    endpoint = parsed.path or "/"
    query = parsed.query
    # Current API query parameters are symbols/IDs. Still sanitize defensively.
    query = _redact_text(query, 250)
    detail = _response_detail(response)
    message = f"{service} HTTP {response.status_code} sur {endpoint}"
    if query:
        message += f"?{query}"
    if detail:
        message += f" — {detail}"
    return message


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
    encrypted = _fernet().encrypt(
        json.dumps(state, separators=(",", ":")).encode("utf-8")
    )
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
                raise RuntimeError(
                    "QUESTRADE_REFRESH_TOKEN absent et aucun état chiffré"
                )
            self.state = {"refresh_token": initial}
        self._ensure_access_token()

    def _refresh(self):
        refresh_token = self.state.get("refresh_token")
        if not refresh_token:
            raise RuntimeError("Refresh token Questrade absent")

        try:
            response = requests.post(
                LOGIN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
                timeout=_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise RuntimeError(
                f"Questrade OAuth: erreur réseau pendant le renouvellement "
                f"({type(exc).__name__}: {_redact_text(exc)})"
            ) from exc

        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise RuntimeError(_http_error_message(response, "Questrade OAuth")) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            body = _redact_text(response.text, 500)
            raise RuntimeError(
                "Questrade OAuth: réponse HTTP réussie mais JSON illisible"
                + (f" — body={body}" if body else "")
            ) from exc

        required = ("access_token", "refresh_token", "api_server", "expires_in")
        if not isinstance(payload, dict) or any(not payload.get(k) for k in required):
            safe_payload = _redact_text(json.dumps(payload, default=str), 500)
            raise RuntimeError(
                "Réponse OAuth Questrade incomplète"
                + (f" — réponse={safe_payload}" if safe_payload else "")
            )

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
        # Persist the rotated single-use token before any market-data call.
        _write_state(self.state)
        print("   🔐 Questrade OAuth: jeton renouvelé et état chiffré sauvegardé.",
              flush=True)

    def _ensure_access_token(self):
        if (
            not self.state.get("access_token")
            or float(self.state.get("expires_at", 0)) <= time.time() + 90
        ):
            self._refresh()

    def request(self, path, params=None, retry_auth=True):
        self._ensure_access_token()
        url = self.state["api_server"].rstrip("/") + "/" + path.lstrip("/")
        try:
            response = self.session.get(
                url,
                params=params,
                headers={
                    "Authorization": "Bearer " + self.state["access_token"]
                },
                timeout=_TIMEOUT,
            )
        except requests.RequestException as exc:
            parsed = urlparse(url)
            raise RuntimeError(
                f"Questrade réseau sur {parsed.path} "
                f"({type(exc).__name__}: {_redact_text(exc)})"
            ) from exc

        if response.status_code == 401 and retry_auth:
            print(
                f"   ⚠️ Questrade HTTP 401 sur {urlparse(response.url).path}; "
                "tentative unique de renouvellement OAuth.",
                flush=True,
            )
            self._refresh()
            return self.request(path, params=params, retry_auth=False)

        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise RuntimeError(_http_error_message(response, "Questrade")) from exc

        try:
            return response.json()
        except ValueError as exc:
            body = _redact_text(response.text, 500)
            raise RuntimeError(
                f"Questrade réponse JSON illisible sur {urlparse(response.url).path}"
                + (f" — body={body}" if body else "")
            ) from exc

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
        unresolved = []
        for ticker in missing:
            prefix = ticker.split(".", 1)[0]
            try:
                payload = self.request("symbols/search", params={"prefix": prefix})
                rows = payload.get("symbols", payload.get("symbol", [])) or []
            except Exception as exc:
                print(
                    f"   ⚠️ Questrade recherche symbole {ticker} échouée: "
                    f"{_redact_text(exc)}",
                    flush=True,
                )
                unresolved.append(ticker)
                continue

            suffix = ticker.rsplit(".", 1)[-1] if "." in ticker else ""
            exchange_pref = {
                "TO": "TSX",
                "V": "TSXV",
                "NE": "NEO",
                "CN": "CSE",
            }.get(suffix)
            candidates = []
            for row in rows:
                if (
                    str(row.get("currency", "")).upper() != "CAD"
                    or not row.get("isQuotable", False)
                ):
                    continue
                sym = str(row.get("symbol", "")).upper()
                exch = str(row.get("listingExchange", "")).upper()
                if sym == ticker:
                    candidates = [row]
                    break
                if (
                    exchange_pref
                    and exch == exchange_pref
                    and sym.split(".", 1)[0] == prefix
                ):
                    candidates.append(row)

            if not candidates:
                # Accept only a unique CAD candidate for the exact root.
                candidates = [
                    row for row in rows
                    if str(row.get("currency", "")).upper() == "CAD"
                    and row.get("isQuotable", False)
                    and str(row.get("symbol", "")).upper().split(".", 1)[0] == prefix
                ]

            if len(candidates) == 1:
                found[str(candidates[0]["symbol"]).upper()] = candidates[0]
            else:
                unresolved.append(ticker)
                reason = "aucune correspondance CAD cotable" if not candidates else (
                    f"{len(candidates)} correspondances CAD ambiguës"
                )
                print(
                    f"   ⚠️ Questrade symbole {ticker}: {reason}; "
                    "aucune substitution effectuée.",
                    flush=True,
                )

        if unresolved:
            print(
                f"   ℹ️ Questrade: {len(unresolved)}/{len(names)} symbole(s) "
                "non résolu(s): " + ", ".join(unresolved[:20])
                + ("…" if len(unresolved) > 20 else ""),
                flush=True,
            )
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
                matches = [
                    v for k, v in symbol_rows.items()
                    if k.split(".", 1)[0] == prefix
                    and str(v.get("currency", "")).upper() == "CAD"
                ]
                if len(matches) == 1:
                    row = matches[0]
            if row and row.get("symbolId") is not None:
                by_id[int(row["symbolId"])] = (ticker, row)

        if not by_id:
            print(
                f"   ⚠️ Questrade: aucun symbolId exploitable pour "
                f"{len(tickers)} ticker(s) demandé(s).",
                flush=True,
            )
            return {}

        result = {}
        rejected = {}
        ids = list(by_id)
        for start in range(0, len(ids), 100):
            batch_ids = ids[start:start + 100]
            payload = self.request(
                "markets/quotes",
                params={"ids": ",".join(map(str, batch_ids))},
            )
            returned = payload.get("quotes", []) or []
            returned_ids = set()

            for quote in returned:
                sid = quote.get("symbolId")
                pair = by_id.get(int(sid)) if sid is not None else None
                if not pair:
                    continue

                requested, symrow = pair
                returned_ids.add(int(sid))

                delay = quote.get("delay")
                if delay not in (False, 0):
                    rejected["cote différée"] = rejected.get("cote différée", 0) + 1
                    print(
                        f"   ⚠️ Questrade {requested}: cote différée "
                        f"(delay={delay}); repli source actuelle.",
                        flush=True,
                    )
                    continue

                if quote.get("isHalted"):
                    rejected["titre suspendu"] = rejected.get("titre suspendu", 0) + 1
                    print(
                        f"   ⚠️ Questrade {requested}: titre suspendu; "
                        "repli source actuelle.",
                        flush=True,
                    )
                    continue

                if str(symrow.get("currency", "")).upper() != "CAD":
                    rejected["devise non CAD"] = rejected.get("devise non CAD", 0) + 1
                    print(
                        f"   ⚠️ Questrade {requested}: devise du symbole "
                        "résolu différente de CAD; cotation ignorée.",
                        flush=True,
                    )
                    continue

                last = quote.get("lastTradePrice")
                bid, ask = quote.get("bidPrice"), quote.get("askPrice")
                price = (
                    last
                    if isinstance(last, (int, float)) and last > 0
                    else None
                )
                if price is None and bid and ask and bid > 0 and ask > 0:
                    price = (float(bid) + float(ask)) / 2.0

                if price is None:
                    rejected["aucun prix exploitable"] = (
                        rejected.get("aucun prix exploitable", 0) + 1
                    )
                    print(
                        f"   ⚠️ Questrade {requested}: réponse reçue, mais aucun "
                        f"prix exploitable (last={last}, bid={bid}, ask={ask}).",
                        flush=True,
                    )
                    continue

                q = dict(quote)
                q["_questrade_price"] = float(price)
                q["_questrade_symbol"] = str(quote.get("symbol", "")).upper()
                result[requested] = q

            missing_ids = set(batch_ids) - returned_ids
            for sid in missing_ids:
                requested, _ = by_id[sid]
                rejected["aucune quote retournée"] = (
                    rejected.get("aucune quote retournée", 0) + 1
                )
                print(
                    f"   ⚠️ Questrade {requested}: aucune cotation retournée "
                    f"pour symbolId={sid}.",
                    flush=True,
                )

        if rejected:
            summary = ", ".join(f"{reason}: {count}" for reason, count in rejected.items())
            print(f"   ℹ️ Questrade rejets de cotations — {summary}.", flush=True)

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
    print(
        "✅ Questrade OAuth prêt; état du refresh token chiffré et sauvegardé.",
        flush=True,
    )
    return True


def prefetch_quotes(tickers):
    global _QUOTES
    if not os.environ.get("QUESTRADE_REFRESH_TOKEN") and not STATE_PATH.exists():
        print(
            "ℹ️ Questrade désactivé: aucun secret initial ni état chiffré.",
            flush=True,
        )
        return {}

    ca = [
        t for t in dict.fromkeys(tickers)
        if isinstance(t, str)
        and t.upper().endswith((".TO", ".V", ".NE", ".CN"))
    ]
    if not ca:
        return {}

    try:
        fresh = _client().quotes(ca)
        _QUOTES.update(fresh)
        print(
            f"📡 Questrade: {len(fresh)}/{len(ca)} cotations CA Level 1 "
            "utilisables (non différées).",
            flush=True,
        )
    except Exception as exc:
        print(
            "⚠️ Questrade indisponible; repli sur les sources de cotation "
            f"existantes. Détail: {_redact_text(exc)}",
            flush=True,
        )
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
            out["regularMarketTime"] = int(
                datetime.fromisoformat(
                    trade_time.replace("Z", "+00:00")
                ).timestamp()
            )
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

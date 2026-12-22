# ============================================================
# NORTHSENTINEL CA ONLY — WEALTHSIMPLE / WEBULL — INTRADAY LONG ONLY
# Risk-off: actions à force relative + univers dédié de 20 ETF inversés
# VERSION TP UNIQUE ANCRÉ STRUCTURELLEMENT
#
# 2 CRONS EXTERNES :
#   - AM : déclenché à 09:30 ET → scans 09:45, 10:30, 11:15
#   - PM : déclenché à 14:00 ET → scans 14:00, 15:00
#
# >>> v4 — CORRECTIFS COHÉRENCE 2026-11-02 (post-diagnostic) <<<
#   P0 — bugs bloquants :
#     C3. choppy_score_penalty : 1 → 0
#     C4. SL auto-élargi au minimum au lieu d'être rejeté
#     C5. Précision R/R : tolérance 1e-6
#   P1 — calibration / cohérence :
#     C6. weak_setup_max_rr : 3.5 → 4.5 ; lower_mult : 0.55 → 0.40
#     C8. Synthetic L2 calculé AVANT calibration TP
#     C9. RVOL x0.00 = donnée manquante (pas rejet)
#     C10. rvol_apply_reject_after_min : 585 → 660
#     C11. heldPercentInstitutions manquant → inst_interest neutre (5)
#     C12. Univers nettoyé
#     C13. Compteurs de rejets par scan
#   Application de sl_mult_adj du régime (High Vol élargit le buffer)
#
# >>> v4.1 — CORRECTIFS BIAIS DIRECTIONNEL 2026-11-03 (post-jour 1) <<<
#       EMP-A, GIB-A, OTEX, DSG, CS, BAM, BN, NTR, AQN, REI-UN, QSR,
#       GIL, TRI, ABX, K, WN, IFC, AEM, WPM, EQX, CAR-UN…). À 09:45
#       le volume cumulé est ~4% du volume quotidien, un seuil de 0.3
#       exige 8× le volume normal → élimination automatique.
#       Le RVOL intraday reste seul juge de liquidité (correctement
#       normalisé par construction).
#       Motif : symétrie avec gap_min_long = +0.5. Avec l'ancien ratio
#       mécaniquement deux fois plus faible que pour la borne LONG.
#       (remplacé en v4.2/v4.3, voir F4 et F5)
#
# >>> v4.2 — RÈGLE DIVERSITÉ DE TYPE 2026-11-04 <<<
#   F4. Sélection finale stricte top-down :
#       - Scorer top 1 + top 2 (stocks + ETFs confondus par priority_score)
#       - Sinon (même type OU même direction) → envoyer UNIQUEMENT top 1
#       Corrige la régression du 04/11 (ZUB.TO ETF LONG + ZEO.TO ETF
#       dans main().
#
# >>> v4.3 — RÈGLE DIVERSITÉ DE TYPE DÉFINITIVE 2026-11-04 <<<
#   F5. _select_top_candidates_with_diversity_rules() est appelée dans
#       main() à la place de _select_best_per_direction().
#       Comportement :
#         - 2 same-type + same-direction          → 1 setup
#         - 2 same-type + opposite-direction      → 1 setup (interdit)
#         - 2 different-type + same-direction     → 1 setup
#         - 2 different-type + opposite-direction → 2 setups (seul cas)
#       Les logs de refus indiquent désormais la raison exacte
#       (même type ET même direction / même type / même direction).
#       _select_best_per_direction est conservée (legacy) mais
#       n'est plus appelée.
#
# >>> v4.4 — PERFORMANCE & DIAGNOSTIC (phase 1) <<<
#   P1. Flux RSS (CBC, Financial Post) téléchargés UNE fois par scan
#       (refresh_rss_cache) au lieu d'une fois par ticker.
#   P2. Sortie anticipée : score + 1 < minimum -> rejet avant news et
#       historique 5 min (la news ne peut valoir qu'un point).
#       ETFs : filtre de score avant le téléchargement de structure.
#   P3. get_market_cap_category réutilise `info` (plus de 2e .info).
#   P4. UN seul téléchargement 1 min par ticker (HTTP_SESSION + retry),
#       partagé entre VWAP/POC et Synthetic L2 (3 -> 1 appels).
#       VWAP/POC calculés localement avec les MÊMES formules que
#       pro_volume_profile.py, qui n'est plus importé ni modifié
#       (l'autre bot qui l'utilise n'est pas impacté).
#   P5. Régime : barre quotidienne partielle exclue (flag
#       regime.exclude_partial_bar) ; logs de diagnostic enrichis
#       (tendance, SMA20/50, ADX).
#   P6. Chronométrage par phase + compteur vwap_na (VWAP/POC manquants).
#
# >>> v4.5 — ROBUSTESSE & PLANIFICATION (2026-11-11) <<<
#   R1. Calendrier TSX : un férié tombant un week-end est reporté au prochain
#       jour ouvrable libre (Boxing Day 2026 -> lundi 28/12 ; 2027 -> 27 et
#       28/12). L'ancienne règle (samedi -> vendredi) ouvrait ces jours-là.
#   R3. Pannes de données distinguées des rejets (data_missing) ; erreurs
#       réseau comptées par scan (DATA_ERRORS) ; exceptions typées dans les logs.
#   R4. Telegram : 3 tentatives, gestion du 429, repli en texte brut si le HTML
#       est refusé, token + chat_id vérifiés.
#   R5. PLANIFICATION : créneaux traités un à un avec RATTRAPAGE (jusqu'à 12 min
#       de retard) ; créneau manqué signalé sur Telegram ; un scan qui plante
#       n'empêche plus les créneaux suivants (try/except par scan) ; plus de
#       report de +60 min quand un scan déborde ; fin de session = plus aucun
#       créneau à traiter (plus d'heure de fin fixe qui coupait le 11:15).
#   R6. Fraîcheur des cotes : âge loggé et signalé dans les LOGS au-delà de
#       20 min ; re-cotation des setups retenus avant envoi (dérive loggée).
#   R7. Interrupteurs DÉSACTIVÉS par défaut (data_robustness) :
#       rvol_for_volume_signals (RVOL intraday à la place du volume cumulé)
#       missing_data_gives_point=False (donnée absente = 0 point).
#       Comptage des "points gratuits" toujours actif (visibilité).
#   R8. Paramètres sans effet marqués "INACTIF" dans CONFIG (aucun changement).
#
# >>> v4.6 — QUANTITÉ PAR PALIERS (2026-11-11) <<<
#   Q1. QUANTITY = palier x quantité maximale autorisée (10 % du capital),
#       palier = f(VERDICT, CONVICTION, RANK), quels que soient régime, biais
#       de marché et direction :
#           VERDICT   : Strong -> 100 %, Favorable -> 67 %, Mixed -> 33 %
#           CONVICTION: Low retire un cran (plancher 33 %) ; High/Moderate = 0
#       Reprend tes 3 règles (Strong+High/Moderate = 100 % ; Favorable+Moderate
#       = 67 % ; Mixed+Low = 33 %) et comble les 6 autres combinaisons.
#   Q2. RANK 2/2 : palier plafonné à 67 %.
#   Q3. RVOL intraday ACTIVÉ pour les signaux de volume
#       (data_robustness.rvol_for_volume_signals = True) : le volume cumulé du
#       jour sous-estimait mécaniquement le volume le matin et faussait
#       VERDICT/CONVICTION, désormais utilisés pour dimensionner. Le scan loggue
#       la répartition Verdict x Conviction des candidats pour calibrer.
#   Pas de plafond d'exposition par scan : un seul setup est exécuté par message.
#
# >>> v4.7 — MESSAGES TELEGRAM INCHANGÉS (2026-11-11) <<<
#   Structure et contenu des messages Telegram strictement identiques à la v4.4
#   (en-tête, bloc setup, « No valid setup », fin de session). Seule la VALEUR
#   de la ligne QUANTITY résulte des paliers v4.6. Retirés des messages : ligne
#   SIZING, âge de cote, dérive de prix (désormais dans les logs). Messages
#   supplémentaires (créneau manqué, scan en échec) désactivés par défaut :
#   scheduling.notify_missed_slot / notify_scan_failure.
#
# >>> v4.10 — PRIORITÉ D'ADMISSIBILITÉ TELEGRAM (2026-12-20) <<<
#   E1. Strong/Favorable High ou Moderate : admissibles normalement.
#   E2. Strong/Low >=3/5 : pleinement admissible, sans condition de repli.
#   E3. Favorable/Low >=3/5 : admissible uniquement en repli, si aucun
#       Strong/Favorable High ou Moderate n'est sélectionné.
#   E4. Mixed et Low avec moins de 3/5 critères verts restent exclus.
#   Le comptage Low conserve les seuils adaptés aux ETF inversés.
#   Filtres d'analyse, SL/TP, sizing et format Telegram inchangés.
# >>> v4.11 — CANDIDATS NON ADMIS À SURVEILLER (2026-12-21) <<<
#   W1. Si aucun setup n'est envoyé, le message Telegram peut afficher le
#       meilleur candidat Stock et/ou ETF non admis, classé avec le priority_score
#       existant, avec son motif réel d'exclusion et ses niveaux TP/SL.
#   Aucun changement aux filtres, règles d'admissibilité, sélection, sizing,
#   calculs SL/TP ou messages des setups admis.
# >>> v4.12 — WATCH ONLY : CAPTURE DES REJETS TP/SL 2026-12-21 <<<
#   Les candidats techniquement qualifiés rejetés aux étapes SL/TP/RR sont
#   conservés séparément pour la section informative Telegram, sans réintégrer
#   les listes admissibles ni modifier les filtres ou la sélection de trading.
# ============================================================

import requests
import yfinance as yf
import pandas as pd
import time
import random
import os
import sys
import re
import logging
import warnings
import json
from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup
import pytz
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


logging.getLogger("yfinance").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.CRITICAL)

# LIVE LOGS — chaque print part immédiatement (GitHub Actions ne doit pas attendre la fin du step)
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass
warnings.filterwarnings("ignore")

CONFIG = {
    "market": "CA",
    "capital": 1_000_000,
    "risk_per_trade": 0.02,
    "max_capital_per_position": 0.10,
    "max_spread_pct": 5.0,
    "max_spread_pct_inverse_etf": 0.40,
    "risk_off_flatten_time": "15:55",  # clôture manuelle impérative avant 16:00 ET
    "score_min_stocks": 5,
    "score_min_etfs": 4,
    "price_min_stocks": 5.00,
    "price_min_etfs": 10.00,
    "price_max_stocks": 300.00,
    "price_max_etfs": 300.00,
    "scan_interval_minutes": 60,

    "position_management": {
        "qty1_pct": 100.0,
        "qty2_pct": 0.0,
    },

    "technical_structure": {
        "enabled": True,
        "intraday_period": "5d",
        "intraday_interval": "5m",
        "lookback_bars": 48,
        "swing_window": 3,                       # INACTIF : non lu par le code
        "structure_buffer_atr": 0.35,
        "min_sl_atr": 0.55,
        "max_sl_atr": 3.00,
        "min_sl_pct": 0.35,
        "max_sl_pct": 3.00,
        "breakout_tolerance_pct": 0.35,
        "support_resistance_tolerance_pct": 0.50,
        "reject_if_structure_unavailable": True,  # INACTIF : non lu par le code
        "require_room_to_tp": True               # INACTIF : non lu par le code
    },

    "synthetic_l2": {
        "enabled": True,
        "interval": "1m",
        "min_bars": 15,
        "lookback_bars": 30,
        "recent_window": 5,
        "medium_window": 15,
        "strong_threshold": 75,
        "supportive_threshold": 60,
        "neutral_threshold": 40,
        "weak_threshold": 25,
        "bonus_strong": 3.0,
        "bonus_supportive": 1.5,
        "penalty_weak": -2.0,
        "penalty_bad": -4.0,
        "priority_threshold_for_pair": 12.0      # INACTIF : legacy (v4.1)
    },

    "direction_control": {"enable_longs": True},

    "regime": {
        "enabled": True,
        "exclude_partial_bar": True,   # v4.4 — P5
        "benchmark_ticker": "^GSPTSE",
        "lookback_period": "6mo",
        "adx_period": 14,
        "atr_period": 14,
        "atr_percentile_window": 60,
        "trend_adx_threshold": 20,
        "high_vol_atr_percentile": 75,
        "low_vol_atr_percentile": 25,
        "counter_trend_gap_penalty": 0.5,
        "choppy_score_penalty": 0,
        "sl_mult_high_vol": 1.25,
        "sl_mult_low_vol": 0.90,
        "tp_mult_ranging": 0.90,
        "min_rr_by_regime": {
            "Trending-Up": 1.6,
            "Trending-Down": 1.6,
            "Ranging": 2.0,
            "Choppy-Volatile": 2.2,
            "Unknown": 2.0
        },
        "min_rr_default": 2.0
    },

    "tp_calibration": {
        "enable": True,
        "counter_trend_regime_mult": {
            "Trending-Down_LONG": 0.80,
        },
        "conviction_mult": {
            "Low": 0.85,
            "Moderate": 0.92,
            "High": 1.00,
        },
        "inst_interest_mult": {
            "le3": 0.90,
            "eq4": 0.95,
            "ge5": 1.00,
        },
        "time_caps": [
            {"end_min": 600,  "cap_pct": None, "atr_mult": None},
            {"end_min": 690,  "cap_pct": 5.5,  "atr_mult": 4.5},
            {"end_min": 840,  "cap_pct": 4.5,  "atr_mult": 3.5},
            {"end_min": 1440, "cap_pct": 3.5,  "atr_mult": 3.0},
        ],
        "weak_setup_max_rr": 4.5,
        "atr_hard_cap_mult": 1.5,
    },

    "intraday_filters": {
        "timing_penalty_windows": [
            # INACTIF en pratique : le 1er scan démarre à 09:45 (585), hors de cette fenêtre
            {"start_min": 570, "end_min": 585, "penalty": 1},
        ],

        "rvol_enabled": True,
        "rvol_strong_threshold": 2.0,
        "rvol_moderate_threshold": 1.2,
        "rvol_weak_threshold": 0.8,
        "rvol_reject_below": 0.5,
        "rvol_bonus_strong": 1.5,
        "rvol_bonus_moderate": 0.5,
        "rvol_penalty_weak": -1.0,
        "rvol_apply_reject_after_min": 660,

        "structural_tp_enabled": True,   # INACTIF : le TP structurel est toujours actif
        "structural_tp_atr_lower_mult": 0.25,
        "structural_tp_atr_upper_mult": 1.20,
    },

    "scheduling": {
        "catchup_grace_min": 12,       # un créneau peut démarrer jusqu'à 12 min en retard
        "notify_missed_slot": False,   # True = message Telegram si un créneau est définitivement manqué (log toujours écrit)
        "notify_scan_failure": False,  # True = message Telegram si un scan plante (log toujours écrit)
    },

    "data_robustness": {
        "quote_warn_after_min": 20,    # avertir si la cote a plus de 20 min
        "requote_before_send": True,   # re-coter les setups retenus juste avant l'envoi
        "drift_warn_pct": 0.30,        # avertir si le prix a bougé de plus de 0,30 % depuis le scan
        "rvol_for_volume_signals": True,    # v4.6 : True = RVOL intraday ; False = volume cumulé (historique)
        "missing_data_gives_point": False,  # donnée absente = 0 point
    },

    "telegram": {
        "max_attempts": 3,
    },

    "position_sizing": {
        "enabled": True,               # False = quantité maximale pour tous les setups (comportement v4.5)
        "tiers_pct": [33, 67, 100],    # paliers : Mixed, Favorable, Strong
        "low_conviction_notches": 1,   # CONVICTION Low : retire 1 cran (plancher = 1er palier)
        "rank2_cap_pct": 67,           # RANK 2/2 : palier plafonné
    },

    "tickers": {
        "stocks": [
            "MFC.TO", "GWO.TO", "POW.TO", "SU.TO", "CNQ.TO",
            "WCP.TO", "CCO.TO", "ATH.TO", "ABX.TO", "K.TO",
            "LUN.TO", "FM.TO", "T.TO", "BCE.TO", "RCI-B.TO",
            "BB.TO", "LSPD.TO", "AC.TO", "CAE.TO",
            "BNS.TO",
            "ATZ.TO", "GRGD.TO", "SPCX.TO", "ATD.TO",
            "MRU.TO", "L.TO", "EMP-A.TO", "CP.TO", "CNR.TO",
            "TFII.TO", "MDA.TO", "CGO.TO", "QBR-B.TO",
            "IFC.TO", "SLF.TO", "RBA.TO", "CGY.TO",
            "NA.TO",
            "GIB-A.TO", "OTEX.TO", "DSG.TO", "CS.TO",
            "CAR-UN.TO",
            "AEM.TO", "WPM.TO", "EQX.TO", "LUG.TO",
            "BEP-UN.TO", "BAM.TO", "BN.TO", "NTR.TO",
            "TD.TO", "CM.TO", "AQN.TO",
            "ENB.TO", "ARX.TO", "VET.TO", "REI-UN.TO", "TCW.TO",
            "TSAT.TO", "IVN.TO", "HBM.TO", "MTY.TO", "QSR.TO",
            "SHOP.TO",
            "WN.TO", "HPS-A.TO", "EXE.TO",
            "TOI.V", "ZDC.V", "QNC.V",
            "BTE.TO", "EQB.TO", "TRI.TO", "GIL.TO"
        ],
        "inverse_etfs": [
            "CNDI.TO", "CNDD.TO", "SCND.TO", "CFOD.TO", "NRGD.TO", "GDXD.TO",
            "SPXI.TO", "SPXD.TO", "SSPX.TO", "QQI.TO", "QQD.TO", "SQQQ.TO",
            "SRSL.TO", "SOXS.NE", "STLT.NE",
            "HOD.TO", "HND.TO", "GLDD.TO", "SLVD.TO", "BITI.TO"
        ],
        "etfs": [
            "XFN.TO", "ZEB.TO", "XEG.TO", "ZEO.TO", "XGD.TO",
            "XMA.TO", "XST.TO", "XRE.TO", "XUT.TO",
            "ZSP.TO", "XIC.TO", "HCLN.TO", "HHIS.TO", "HXS.TO",
            "HXQ.TO", "VFV.TO", "XQQ.TO", "HHL.TO", "TXF.TO",
            "HUTL.TO", "ZDI.TO", "FIE.TO",
            "FBTC.TO", "ZWA.TO",
            "XIU.TO", "ZCN.TO", "HNU.TO", "HOU.TO", "ZUB.TO",
            "ZFL.TO", "DLR.TO", "ZWB.TO", "HXT.TO",
            "BTCC.TO", "XEF.TO", "XEC.TO", "ZAG.TO"
        ]
    }
}

MONTREAL_TZ = pytz.timezone("America/Toronto")

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_CA_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CA_CHAT_ID")

GITHUB_EVENT = os.environ.get("GITHUB_EVENT_NAME", "")
IS_MANUAL_RUN = (GITHUB_EVENT == "workflow_dispatch") or sys.stdin.isatty()

CAPITAL = CONFIG["capital"]
RISK_PER_TRADE = CONFIG["risk_per_trade"]
MAX_CAPITAL_PER_POSITION = CONFIG["max_capital_per_position"]
MAX_SPREAD_PCT = CONFIG["max_spread_pct"]
SCORE_MIN_STOCKS = CONFIG["score_min_stocks"]
SCORE_MIN_ETFS = CONFIG["score_min_etfs"]
PRICE_MIN_STOCKS = CONFIG["price_min_stocks"]
PRICE_MIN_ETFS = CONFIG["price_min_etfs"]
PRICE_MAX_STOCKS = CONFIG["price_max_stocks"]
PRICE_MAX_ETFS = CONFIG["price_max_etfs"]
SCAN_INTERVAL = CONFIG["scan_interval_minutes"]

POSITION_CONFIG = CONFIG["position_management"]
QTY1_PCT = float(POSITION_CONFIG["qty1_pct"])
QTY2_PCT = float(POSITION_CONFIG["qty2_pct"])
TECH_STRUCTURE_CONFIG = CONFIG["technical_structure"]

if QTY1_PCT <= 0 or QTY2_PCT < 0 or abs((QTY1_PCT + QTY2_PCT) - 100.0) > 1e-9:
    raise ValueError("position_management.qty1_pct + qty2_pct doit être égal à 100%.")
STOCK_TICKERS = CONFIG["tickers"]["stocks"]
ETF_TICKERS = CONFIG["tickers"]["etfs"]
INVERSE_ETF_TICKERS = CONFIG["tickers"]["inverse_etfs"]
INVERSE_ETF_SET = set(INVERSE_ETF_TICKERS)
INVERSE_ETF_1X_SET = {"CNDI.TO", "SPXI.TO", "QQI.TO", "BITI.TO"}
RS_CONFIG = {"benchmark": "XIC.TO", "long_window": 20, "recent_window": 5,
             "min_rs20": 1.0, "min_rs5": 0.0, "high_rs20": 2.0}
_RS_BENCHMARK_CACHE = None
_RS_CACHE = {}
SYNTHETIC_L2_CONFIG = CONFIG["synthetic_l2"]
REGIME_CONFIG = CONFIG["regime"]
INTRADAY_FILTERS = CONFIG["intraday_filters"]
TP_CALIBRATION = CONFIG["tp_calibration"]
SCHED_CONFIG = CONFIG["scheduling"]
ROBUST_CONFIG = CONFIG["data_robustness"]
SIZING_CONFIG = CONFIG["position_sizing"]


_TP_SOURCE_ABBR = {
    "VWAP": "VWAP",
    "POC": "POC",
    "ORB-High": "ORB-H",
    "ORB-Low": "ORB-L",
    "PriorHigh": "PDH",
    "PriorLow": "PDL",
    "SwingHigh": "SwH",
    "SwingLow": "SwL",
    "Structure": "Struct",
    "Round0.10": "R0.10",
    "Round0.25": "R0.25",
    "Round0.50": "R0.50",
    "Round1.00": "R1.00",
    "Round5.00": "R5.00",
    "Round10.00": "R10.00",
}

RSS_FEEDS = [
    "https://www.cbc.ca/webfeed/rss/rss-business",
    "https://business.financialpost.com/feed/"
]

def create_session():
    session = requests.Session()
    retry = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=["GET"])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0",
        "Accept-Language": "en-US,en;q=0.9"
    })
    return session

HTTP_SESSION = create_session()

DATA_ERRORS = {}
TP_SL_DIAGNOSTICS = []
WATCH_ONLY_CANDIDATES = []
TP_SL_DIAGNOSTICS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tp_sl_diagnostics.json")
TP_SL_DIAGNOSTICS_RETENTION_DAYS = 30

def _record_tp_sl_diagnostic(ticker, instrument_type, stage, reason, **metrics):
    """Conserve le diagnostic et capture séparément le candidat rejeté pour Watch Only."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "ticker": ticker, "instrument_type": instrument_type,
        "stage": stage, "reason": reason,
    }
    for key, value in metrics.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            record[key] = value
        else:
            try:
                record[key] = json.loads(json.dumps(value, default=str))
            except Exception:
                record[key] = str(value)

    # Capture depuis les variables locales d'analyse au point exact du rejet.
    # Le snapshot n'est jamais renvoyé à analyze_* et ne peut donc pas devenir tradable.
    try:
        local = sys._getframe(1).f_locals
        required = ("price", "gap", "direction", "score", "confidence", "inst_score")
        if all(k in local and local[k] is not None for k in required):
            is_inverse = bool(local.get("is_inverse_etf", False))
            is_inverse_1x = bool(local.get("is_inverse_1x", False))
            l2_score = local.get("l2_score")
            if l2_score is None:
                try:
                    l2 = calculate_synthetic_l2(
                        ticker=ticker, direction=local["direction"],
                        current_price=local["price"],
                        spread_pct=local.get("spread_pct", 0.0),
                        vwap=local.get("vwap"), poc=local.get("poc"),
                        verbose=False, hist=local.get("hist_1m")
                    )
                    l2_score = l2.get("score", 50)
                except Exception:
                    l2_score = 50
            candidate = {
                "ticker": ticker, "price": float(local["price"]),
                "gap": float(local["gap"]), "direction": local["direction"],
                "score": int(local["score"]),
                "confidence": float(local["confidence"]),
                "vol_ratio": float(local.get("vol_signal", local.get("vol_ratio", 1.0)) or 1.0),
                "inst_interest": float(local["inst_score"]),
                "vwap": local.get("vwap"), "poc": local.get("poc"),
                "synthetic_l2_score": float(l2_score if l2_score is not None else 50),
                "is_inverse_etf": is_inverse, "is_inverse_1x": is_inverse_1x,
                "rs20": (local.get("rs_data") or {}).get("rs20"),
                "rs5": (local.get("rs_data") or {}).get("rs5"),
                "rs_valid": bool((local.get("rs_data") or {}).get("rs_valid", False)),
                "spread_pct": float(local.get("spread_pct", 0.0) or 0.0),
                "rvol_intraday": local.get("rvol"),
                "atr_pct": local.get("atr_pct"),
                "sl_pct": metrics.get("sl_pct", local.get("sl_final") or
                                       (local.get("structural_sl") or {}).get("sl_pct")),
                "tp_pct": metrics.get("tp_pct", local.get("tp_final")),
                "instrument_type": instrument_type,
                "watch_rejection_reason": f"{reason} [{stage}]",
                "watch_rejection_stage": stage,
                "watch_structure": local.get("structure"),
                "watch_structural_sl": local.get("structural_sl"),
                "watch_tp_candidates": local.get("tp_candidates"),
                "is_watch_only": True,
            }
            # Niveaux SL/TP explicitement inconnus restent inconnus : aucun niveau inventé.
            if candidate["sl_pct"] is not None:
                candidate["sl_pct"] = float(candidate["sl_pct"])
            if candidate["tp_pct"] is not None:
                candidate["tp_pct"] = float(candidate["tp_pct"])
            WATCH_ONLY_CANDIDATES.append(candidate)
            record["watch_candidate_captured"] = True
        else:
            record["watch_candidate_captured"] = False
    except Exception as capture_error:
        record["watch_candidate_captured"] = False
        record["watch_capture_error"] = type(capture_error).__name__

    TP_SL_DIAGNOSTICS.append(record)
    print("  🧾 TP/SL diagnostic: " + json.dumps(record, ensure_ascii=False, default=str), flush=True)

def _save_tp_sl_diagnostics():
    """Fusionne les rejets du scan au JSON et conserve les 30 derniers jours."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=TP_SL_DIAGNOSTICS_RETENTION_DAYS)
    records = []
    try:
        if os.path.exists(TP_SL_DIAGNOSTICS_FILE):
            with open(TP_SL_DIAGNOSTICS_FILE, "r", encoding="utf-8") as f:
                payload = json.load(f)
            records = payload.get("records", []) if isinstance(payload, dict) else []
    except (OSError, json.JSONDecodeError, AttributeError):
        records = []
    kept = []
    for item in records + TP_SL_DIAGNOSTICS:
        try:
            stamp = datetime.fromisoformat(item.get("timestamp", "").replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            if stamp >= cutoff:
                kept.append(item)
        except (TypeError, ValueError):
            continue
    payload = {
        "schema_version": 1,
        "retention_days": TP_SL_DIAGNOSTICS_RETENTION_DAYS,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "records": kept,
    }
    tmp = TP_SL_DIAGNOSTICS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, TP_SL_DIAGNOSTICS_FILE)
    print(f"  💾 Diagnostics TP/SL sauvegardés : {len(TP_SL_DIAGNOSTICS)} rejet(s) ce scan, {len(kept)} conservé(s) sur 30 jours → {TP_SL_DIAGNOSTICS_FILE}", flush=True)


def _note_error(kind):
    """v4.5 — compte les erreurs réseau/données par type (remis à zéro à chaque scan)."""
    DATA_ERRORS[kind] = DATA_ERRORS.get(kind, 0) + 1

def _reset_data_errors():
    DATA_ERRORS.clear()

def _print_data_errors():
    if DATA_ERRORS:
        detail = " ".join(f"{k}={v}" for k, v in sorted(DATA_ERRORS.items()))
        print(f"  📡 Erreurs réseau/données ce scan : {detail}", flush=True)

def _strip_html(text):
    return re.sub(r"<[^>]+>", "", text)

def send_telegram(message, max_attempts=None):
    """v4.5 — retry, gestion du 429 (retry_after), repli en texte brut si le
    HTML est refusé, token + chat_id vérifiés. Retourne True si envoyé."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("⚠️ Token ou chat_id Telegram manquant", flush=True)
        return False
    attempts = int(max_attempts or CONFIG.get("telegram", {}).get("max_attempts", 3))
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message[:4096], "parse_mode": "HTML"}
    wait = 2
    for attempt in range(1, attempts + 1):
        try:
            r = requests.post(url, json=payload, timeout=10)
            if r.status_code == 200:
                suffix = f" (tentative {attempt})" if attempt > 1 else ""
                print(f"✅ Telegram envoyé{suffix}", flush=True)
                return True
            body = r.text or ""
            if r.status_code == 400 and "parse" in body.lower() and payload.get("parse_mode"):
                print("⚠️ Telegram: format HTML refusé — repli en texte brut", flush=True)
                payload = {"chat_id": TELEGRAM_CHAT_ID, "text": _strip_html(message)[:4096]}
                continue
            if r.status_code == 429:
                try:
                    wait = int(r.json().get("parameters", {}).get("retry_after", 5))
                except Exception:
                    wait = 5
                wait = min(max(wait, 1), 30)
            elif r.status_code >= 500:
                wait = 2 * attempt
            else:
                print(f"❌ Erreur Telegram {r.status_code}: {body}", flush=True)
                return False
            print(f"⚠️ Telegram {r.status_code} — nouvelle tentative dans {wait}s ({attempt}/{attempts})", flush=True)
        except Exception as e:
            wait = 2 * attempt
            print(f"⚠️ Exception Telegram ({attempt}/{attempts}): {type(e).__name__}: {e}", flush=True)
        if attempt < attempts:
            time.sleep(wait)
    print("❌ Telegram: échec après toutes les tentatives", flush=True)
    return False

def send_session_end_message(now, session):
    session_label = "Morning" if session == "morning" else "Afternoon"
    msg = (
        f"🤖 <b>NorthSentinel CA Only</b>™\n"
        f"<i>{session_label} Session ended – {now.strftime('%H:%M')} (ET)</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "🛑 Automatic shutdown completed.\n"
        "⏳ Next session will start at the scheduled time.\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Informational automated signal. Not financial or trading advice.</i>"
    )
    send_telegram(msg)

def _build_ca_holidays(year):
    from datetime import date
    ca = set()
    ca.add(date(year, 1, 1))
    ca.add(date(year, 7, 1))
    ca.add(date(year, 12, 25))
    ca.add(date(year, 12, 26))
    fam = date(year, 2, 1)
    while fam.weekday() != 0:
        fam += timedelta(days=1)
    ca.add(fam + timedelta(days=14))
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    easter = date(year, month, day)
    ca.add(easter - timedelta(days=2))
    vic = date(year, 5, 24)
    while vic.weekday() != 0:
        vic -= timedelta(days=1)
    ca.add(vic)
    civ = date(year, 8, 1)
    while civ.weekday() != 0:
        civ += timedelta(days=1)
    ca.add(civ)
    lab = date(year, 9, 1)
    while lab.weekday() != 0:
        lab += timedelta(days=1)
    ca.add(lab)
    thanks = date(year, 10, 1)
    while thanks.weekday() != 0:
        thanks += timedelta(days=1)
    ca.add(thanks + timedelta(days=7))
    return ca

def _observed_ca_holidays(year):
    """v4.5 — jours fériés TSX observés. Un férié tombant un samedi/dimanche
    est reporté au prochain jour ouvrable libre (lundi, puis mardi si le lundi
    est déjà férié). Ex. : Boxing Day sam. 26/12/2026 -> lun. 28/12 ;
    2027 : Noël sam. -> lun. 27/12, Boxing Day dim. -> mar. 28/12."""
    nominal = sorted(_build_ca_holidays(year))
    observed = {d for d in nominal if d.weekday() < 5}
    for d in nominal:
        if d.weekday() >= 5:
            o = d
            while o.weekday() >= 5 or o in observed:
                o += timedelta(days=1)
            observed.add(o)
    return observed

def is_ca_market_closed(check_date):
    if isinstance(check_date, datetime):
        check_date = check_date.date()
    if check_date.weekday() >= 5:
        return True
    return check_date in _observed_ca_holidays(check_date.year)

def _build_early_close_dates(year):
    from datetime import date
    # À VÉRIFIER auprès de la TSX : seule la veille de Noël (24/12, 13 h) est
    # confirmée par le calendrier officiel consulté ; le 31/12 n'a pas été retrouvé.
    return {date(year, 12, 24): 13, date(year, 12, 31): 13}

def is_early_close(check_date):
    if isinstance(check_date, datetime):
        check_date = check_date.date()
    return check_date in _build_early_close_dates(check_date.year)

def get_early_close_hour(check_date):
    if isinstance(check_date, datetime):
        check_date = check_date.date()
    return _build_early_close_dates(check_date.year).get(check_date)


def get_intraday_flat_cutoff(check_date=None):
    """Heure limite de clôture manuelle: 5 min avant la clôture, au plus tard 15:55 ET."""
    if check_date is None:
        check_date = datetime.now(MONTREAL_TZ)
    early_hour = get_early_close_hour(check_date)
    cutoff = 15 * 60 + 55
    if early_hour is not None:
        cutoff = min(cutoff, early_hour * 60 - 5)
    return cutoff // 60, cutoff % 60

RSS_CACHE = []

def refresh_rss_cache():
    """v4.4 — P1 : télécharge et parse les flux RSS UNE fois par scan."""
    global RSS_CACHE
    items = []
    for feed_url in RSS_FEEDS:
        try:
            r = requests.get(feed_url, timeout=5)
            soup = BeautifulSoup(r.content, "xml")
            for item in soup.find_all("item")[:15]:
                title = item.find("title").text if item.find("title") else ""
                description = item.find("description").text if item.find("description") else ""
                pub_date_str = item.find("pubDate").text if item.find("pubDate") else ""
                try:
                    pub_date = datetime.strptime(pub_date_str, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
                    hours_ago = (datetime.now(timezone.utc) - pub_date).total_seconds() / 3600
                    if hours_ago < 6:
                        items.append({
                            "title": title,
                            "title_u": title.upper(),
                            "desc_u": description.upper(),
                            "hours_ago": hours_ago,
                        })
                except Exception:
                    pass
        except Exception:
            _note_error("rss")
    RSS_CACHE = items
    return len(items)

def get_news_for_ticker(ticker):
    all_news = []
    ticker_clean = ticker.replace(".TO", "").replace(".V", "").upper()
    try:
        params = {"q": f"{ticker_clean}+stock", "hl": "en-CA", "gl": "CA"}
        r = requests.get("https://news.google.com/rss/search", params=params, timeout=5)
        soup = BeautifulSoup(r.content, "xml")
        for item in soup.find_all("item")[:5]:
            title = item.find("title").text if item.find("title") else ""
            pub_date_str = item.find("pubDate").text if item.find("pubDate") else ""
            try:
                pub_date = datetime.strptime(pub_date_str, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
                hours_ago = (datetime.now(timezone.utc) - pub_date).total_seconds() / 3600
                if hours_ago < 6:
                    all_news.append({"title": title, "hours_ago": hours_ago})
            except Exception:
                pass
    except Exception:
        _note_error("news_google")
    for it in RSS_CACHE:
        if ticker_clean in it["title_u"] or ticker_clean in it["desc_u"]:
            all_news.append({"title": it["title"], "hours_ago": it["hours_ago"]})
    seen = set()
    unique_news = []
    for n in all_news:
        if n["title"] not in seen:
            seen.add(n["title"])
            unique_news.append(n)
    unique_news.sort(key=lambda x: x["hours_ago"])
    return unique_news[:5]

def analyze_sentiment(title):
    text = title.lower()
    bullish_strong = ["fda approval", "partnership", "deal", "acquisition", "buyout", "merger", "earnings beat", "upgraded", "breakthrough", "contract awarded", "drill results", "high-grade", "discovery", "resource estimate", "feasibility study", "permit granted", "commercial production", "joint venture", "bought deal", "flow-through", "positive", "upgrade", "record revenue", "guidance raised"]
    bullish = ["growth", "revenue", "profit", "gain", "surge", "rally", "momentum", "expansion", "launch", "agreement", "assay", "buy rating", "outperform", "overweight", "new contract", "granted", "approved", "commenced", "completed", "successful"]
    bearish_strong = ["dilution", "offering", "bankruptcy", "lawsuit", "sec investigation", "delisting", "fda rejection", "clinical failure", "downgraded", "private placement", "unit offering", "permit denied", "cease trade", "suspension", "default", "going concern", "termination", "insider selling", "ceo departure", "investigation", "guidance lowered", "missed estimates"]
    bearish = ["loss", "decline", "drop", "fall", "warning", "concern", "risk", "delay", "delayed", "suspended", "halted", "reduced", "lowered", "restructuring", "layoff", "impairment", "write-down", "debt"]
    score = 0
    if any(w in text for w in bullish_strong):
        score += 2
    elif any(w in text for w in bullish):
        score += 1
    if any(w in text for w in bearish_strong):
        score -= 2
    elif any(w in text for w in bearish):
        score -= 1
    return score

def fetch_intraday_1m(ticker):
    """v4.4 — P4 : UN seul téléchargement 1 min (session courante) par ticker,
    via la session HTTP partagée (retry). Réutilisé par VWAP/POC et Synthetic L2."""
    try:
        h = yf.Ticker(ticker, session=HTTP_SESSION).history(
            period="1d", interval="1m", prepost=False, auto_adjust=False
        )
        if h is None or h.empty:
            _note_error("hist_1m")
            return None
        return h
    except Exception:
        _note_error("hist_1m")
        return None

def compute_vwap_poc(hist):
    """v4.4 — P4 : mêmes formules que pro_volume_profile.calculate_vwap /
    calculate_poc (module partagé avec un autre bot, NON modifié) :
      VWAP = somme(prix typique (H+L+C)/3 x volume) / somme(volume)
      POC  = Close arrondi à 0,01 $ ayant le plus de volume cumulé
    Retourne (None, None) si l'un des deux est indisponible (comme le module).
    Seul écart : volume cumulé nul -> (None, None) au lieu de NaN."""
    try:
        if hist is None or hist.empty or len(hist) < 10:
            return None, None
        volume_total = float(hist["Volume"].sum())
        if not volume_total > 0:
            return None, None
        typical_price = (hist["High"] + hist["Low"] + hist["Close"]) / 3
        vwap = round(float((typical_price * hist["Volume"]).sum() / volume_total), 2)
        price_levels = hist["Close"].round(2)
        poc = round(float(hist.groupby(price_levels)["Volume"].sum().idxmax()), 2)
        return vwap, poc
    except Exception:
        return None, None

def calculate_adx_atr(df, period=14):
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    close = df["Close"].astype(float)

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    atr = tr.rolling(period).mean()
    plus_di = 100 * (plus_dm.rolling(period).mean() / atr.replace(0, pd.NA))
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr.replace(0, pd.NA))

    di_sum = (plus_di + minus_di).replace(0, pd.NA)
    dx = 100 * (plus_di - minus_di).abs() / di_sum
    adx = dx.rolling(period).mean()

    adx_val = adx.dropna().iloc[-1] if len(adx.dropna()) > 0 else None
    atr_val = atr.dropna().iloc[-1] if len(atr.dropna()) > 0 else None
    return adx_val, atr_val

def _default_regime():
    return {
        "regime": "Unknown",
        "bias": "⚪ Neutral",
        "volatility": "Normal",
        "adx": None,
        "atr_pct": None,
        "atr_percentile": None,
        "trend_direction": "Flat",
        "score_min_stock_adj": 0,
        "score_min_etf_adj": 0,
        "gap_min_long_adj": 0.0,
        "sl_mult_adj": 1.0,
        "tp_mult_adj": 1.0
    }

def detect_market_regime(verbose=True):
    default = _default_regime()
    if not REGIME_CONFIG.get("enabled", True):
        return default
    try:
        idx = yf.Ticker(REGIME_CONFIG["benchmark_ticker"], session=HTTP_SESSION)
        hist = idx.history(period=REGIME_CONFIG["lookback_period"], interval="1d")
        if REGIME_CONFIG.get("exclude_partial_bar", True) and hist is not None and not hist.empty:
            try:
                today = datetime.now(MONTREAL_TZ).date()
                if hasattr(hist.index[-1], "date") and hist.index[-1].date() == today:
                    hist = hist.iloc[:-1]
            except Exception:
                pass
        if hist is None or hist.empty or len(hist) < 30:
            if verbose:
                print("⚠️ Régime: historique indice insuffisant, fallback Neutral.", flush=True)
            return default

        close = hist["Close"].astype(float)
        adx, atr = calculate_adx_atr(hist, REGIME_CONFIG["adx_period"])

        sma20 = close.rolling(20).mean()
        sma50 = close.rolling(50).mean() if len(close) >= 50 else None
        current_price = close.iloc[-1]

        atr_pct_series = ((hist["High"] - hist["Low"]).rolling(REGIME_CONFIG["atr_period"]).mean() / close) * 100
        atr_pct_series = atr_pct_series.dropna()
        current_atr_pct = atr_pct_series.iloc[-1] if len(atr_pct_series) > 0 else None
        atr_percentile = None
        if current_atr_pct is not None and len(atr_pct_series) >= REGIME_CONFIG["atr_percentile_window"]:
            window = atr_pct_series.tail(REGIME_CONFIG["atr_percentile_window"])
            atr_percentile = float((window < current_atr_pct).mean() * 100)

        trend_direction = "Flat"
        if sma50 is not None and not sma50.isna().iloc[-1] and not sma20.isna().iloc[-1]:
            if current_price > sma20.iloc[-1] > sma50.iloc[-1]:
                trend_direction = "Up"
            elif current_price < sma20.iloc[-1] < sma50.iloc[-1]:
                trend_direction = "Down"

        if atr_percentile is not None:
            if atr_percentile >= REGIME_CONFIG["high_vol_atr_percentile"]:
                volatility = "High"
            elif atr_percentile <= REGIME_CONFIG["low_vol_atr_percentile"]:
                volatility = "Low"
            else:
                volatility = "Normal"
        else:
            volatility = "Normal"

        is_trending = adx is not None and adx >= REGIME_CONFIG["trend_adx_threshold"]
        if is_trending and trend_direction == "Up":
            regime = "Trending-Up"
            bias = "🟢 Risk-on"
        elif is_trending and trend_direction == "Down":
            regime = "Trending-Down"
            bias = "🔴 Risk-off"
        elif volatility == "High":
            regime = "Choppy-Volatile"
            bias = "⚪ Neutral"
        else:
            regime = "Ranging"
            bias = "⚪ Neutral"

        gap_penalty = REGIME_CONFIG["counter_trend_gap_penalty"]
        score_min_stock_adj = 0
        score_min_etf_adj = 0
        gap_min_long_adj = 0.0
        sl_mult_adj = 1.0
        tp_mult_adj = 1.0

        if regime == "Trending-Down":
            gap_min_long_adj = gap_penalty
        elif regime == "Choppy-Volatile":
            score_min_stock_adj = REGIME_CONFIG["choppy_score_penalty"]
            score_min_etf_adj = REGIME_CONFIG["choppy_score_penalty"]
        elif regime == "Ranging":
            tp_mult_adj = REGIME_CONFIG["tp_mult_ranging"]

        if volatility == "High":
            sl_mult_adj = max(sl_mult_adj, REGIME_CONFIG["sl_mult_high_vol"])
        elif volatility == "Low":
            sl_mult_adj = min(sl_mult_adj, REGIME_CONFIG["sl_mult_low_vol"])

        result = {
            "regime": regime,
            "bias": bias,
            "volatility": volatility,
            "adx": round(float(adx), 1) if adx is not None else None,
            "atr_pct": round(float(current_atr_pct), 2) if current_atr_pct is not None else None,
            "atr_percentile": round(atr_percentile, 0) if atr_percentile is not None else None,
            "trend_direction": trend_direction,
            "is_trending": bool(is_trending),
            "index_price": round(float(current_price), 2),
            "sma20": round(float(sma20.iloc[-1]), 2) if not sma20.isna().iloc[-1] else None,
            "sma50": round(float(sma50.iloc[-1]), 2) if sma50 is not None and not sma50.isna().iloc[-1] else None,
            "score_min_stock_adj": score_min_stock_adj,
            "score_min_etf_adj": score_min_etf_adj,
            "gap_min_long_adj": gap_min_long_adj,
            "sl_mult_adj": round(sl_mult_adj, 2),
            "tp_mult_adj": round(tp_mult_adj, 2)
        }
        if verbose:
            print(
                f"🧭 RÉGIME: {result['regime']} | Bias: {result['bias']} | "
                f"Vol: {result['volatility']} | ADX: {result['adx']} | "
                f"ATR%: {result['atr_pct']} (percentile: {result['atr_percentile']})",
                flush=True
            )
            print(
                f"🧭 DIAG: trending={result['is_trending']} (ADX seuil {REGIME_CONFIG['trend_adx_threshold']}) | "
                f"tendance={result['trend_direction']} | indice={result['index_price']} "
                f"SMA20={result['sma20']} SMA50={result['sma50']} | "
                f"barre partielle exclue={REGIME_CONFIG.get('exclude_partial_bar', True)}",
                flush=True
            )
        return result
    except Exception as e:
        if verbose:
            print(f"⚠️ Régime indisponible, fallback Neutral: {e}", flush=True)
        return default

def get_timing_penalty():
    now = datetime.now(MONTREAL_TZ)
    total = now.hour * 60 + now.minute
    penalty = 0
    for w in INTRADAY_FILTERS.get("timing_penalty_windows", []):
        if w["start_min"] <= total < w["end_min"]:
            penalty += w["penalty"]
    return penalty

def get_counter_trend_tp_mult(direction, regime_name):
    if not TP_CALIBRATION.get("enable", True):
        return 1.0
    if regime_name == "Trending-Down":
        return float(TP_CALIBRATION["counter_trend_regime_mult"].get("Trending-Down_LONG", 0.80))
    return 1.0

def get_conviction_tp_mult(conviction_label):
    if not TP_CALIBRATION.get("enable", True):
        return 1.0
    return float(TP_CALIBRATION["conviction_mult"].get(conviction_label, 1.00))

def get_inst_interest_tp_mult(inst_interest):
    if not TP_CALIBRATION.get("enable", True):
        return 1.0
    if inst_interest <= 3:
        return float(TP_CALIBRATION["inst_interest_mult"]["le3"])
    if inst_interest == 4:
        return float(TP_CALIBRATION["inst_interest_mult"]["eq4"])
    return float(TP_CALIBRATION["inst_interest_mult"]["ge5"])

def get_intraday_tp_cap_pct(atr_pct=None):
    if not TP_CALIBRATION.get("enable", True):
        return None
    now = datetime.now(MONTREAL_TZ)
    total = now.hour * 60 + now.minute
    for entry in TP_CALIBRATION.get("time_caps", []):
        if total < entry.get("end_min", 1440):
            caps = []
            cap_abs = entry.get("cap_pct", None)
            atr_mult = entry.get("atr_mult", None)
            if cap_abs is not None:
                caps.append(float(cap_abs))
            if atr_mult is not None and atr_pct is not None and atr_pct > 0:
                caps.append(float(atr_mult) * float(atr_pct))
            if not caps:
                return None
            return min(caps)
    return None

def get_weak_setup_max_rr(conviction_label, inst_interest):
    if not TP_CALIBRATION.get("enable", True):
        return None
    if conviction_label == "Low" and inst_interest <= 3:
        return float(TP_CALIBRATION.get("weak_setup_max_rr", 4.5))
    return None

def apply_tp_calibration(tp_ref_pct, direction, regime_name, conviction_label,
                          inst_interest, atr_pct=None, verbose=False):
    if not TP_CALIBRATION.get("enable", True) or tp_ref_pct is None:
        return tp_ref_pct, {}

    before = float(tp_ref_pct)
    mult_regime = get_counter_trend_tp_mult(direction, regime_name)
    mult_conv = get_conviction_tp_mult(conviction_label)
    mult_inst = get_inst_interest_tp_mult(inst_interest)

    tp_ref_pct = tp_ref_pct * mult_regime
    tp_ref_pct = tp_ref_pct * mult_conv
    tp_ref_pct = tp_ref_pct * mult_inst

    cap = get_intraday_tp_cap_pct(atr_pct=atr_pct)
    cap_applied = False
    if cap is not None and tp_ref_pct > cap:
        tp_ref_pct = cap
        cap_applied = True

    trace = {
        "before": round(before, 3),
        "after": round(tp_ref_pct, 3),
        "mult_regime": mult_regime,
        "mult_conviction": mult_conv,
        "mult_inst": mult_inst,
        "time_cap": cap,
        "atr_pct": round(float(atr_pct), 3) if atr_pct is not None else None,
        "cap_applied": cap_applied,
        "regime_name": regime_name,
        "conviction": conviction_label,
        "inst_interest": inst_interest,
    }
    if verbose:
        cap_str = f"{cap:.2f}%" if cap is not None else "aucun"
        atr_str = f"{atr_pct:.2f}%" if atr_pct is not None else "N/A"
        print(
            f"     🎛️ TP calib: {before:.2f}% "
            f"×{mult_regime:.2f}(régime {regime_name}) "
            f"×{mult_conv:.2f}(conv {conviction_label}) "
            f"×{mult_inst:.2f}(inst {inst_interest}) "
            f"→ cap {cap_str} (ATR titre {atr_str})"
            f"{' [APPLIQUÉ]' if cap_applied else ''} "
            f"= {tp_ref_pct:.2f}%",
            flush=True
        )
    return tp_ref_pct, trace

def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))

def calculate_candle_flow(df):
    high = df["High"]
    low = df["Low"]
    close = df["Close"]
    candle_range = (high - low).replace(0, pd.NA)
    clv = ((close - low) - (high - close)) / candle_range
    clv = clv.fillna(0).clip(-1, 1)
    return clv

def calculate_synthetic_l2(ticker, direction, current_price, spread_pct, vwap=None, poc=None, verbose=False, hist=None):
    neutral_result = {
        "score": 50.0, "label": "Neutral", "flow": 0.0,
        "volume_acceleration": 1.0, "momentum_pct": 0.0,
        "persistence": 0.5, "vwap_alignment": 0.0,
        "poc_alignment": 0.0, "spread_quality": 0.5,
        "breakout_pressure": 0.0, "bars": 0
    }
    if not SYNTHETIC_L2_CONFIG["enabled"]:
        return neutral_result
    try:
        # v4.4 — P4 : historique 1 min partagé (évite un 3e téléchargement)
        if hist is not None and SYNTHETIC_L2_CONFIG["interval"] != "1m":
            hist = None
        if hist is None:
            ticker_obj = yf.Ticker(ticker, session=HTTP_SESSION)
            hist = ticker_obj.history(period="1d", interval=SYNTHETIC_L2_CONFIG["interval"], prepost=False, auto_adjust=False)
        if hist is None or hist.empty:
            return neutral_result
        required = ["Open", "High", "Low", "Close", "Volume"]
        if not all(col in hist.columns for col in required):
            return neutral_result
        hist = hist.dropna(subset=required)
        try:
            hist = hist.between_time("09:30", "15:30")
        except:
            pass
        hist = hist.tail(SYNTHETIC_L2_CONFIG["lookback_bars"])
        if len(hist) < SYNTHETIC_L2_CONFIG["min_bars"]:
            return neutral_result
        close = hist["Close"].astype(float)
        volume = hist["Volume"].astype(float).fillna(0)
        clv = calculate_candle_flow(hist)
        total_volume = volume.sum()
        flow = float((clv * volume).sum() / total_volume) if total_volume > 0 else 0.0
        recent_window = SYNTHETIC_L2_CONFIG["recent_window"]
        medium_window = SYNTHETIC_L2_CONFIG["medium_window"]
        recent_volume = volume.tail(recent_window).mean()
        previous_volume = volume.iloc[-medium_window:-recent_window].mean()
        volume_acceleration = recent_volume / previous_volume if previous_volume and previous_volume > 0 else 1.0
        volume_acceleration = clamp(volume_acceleration, 0.0, 5.0)
        momentum_period = min(5, len(close) - 1)
        old_price = close.iloc[-momentum_period - 1] if len(close) > momentum_period else close.iloc[0]
        momentum_pct = ((close.iloc[-1] - old_price) / old_price) * 100 if old_price > 0 else 0.0
        recent_returns = close.pct_change().dropna().tail(8)
        if len(recent_returns) > 0:
            aligned = (recent_returns > 0).mean()
            persistence = float(aligned)
        else:
            persistence = 0.5
        vwap_alignment = 0.0
        if vwap and vwap > 0:
            distance_vwap = ((current_price - vwap) / vwap) * 100
            vwap_alignment = 1.0 if distance_vwap >= 0.5 else 0.5 if distance_vwap >= 0 else 0.0 if distance_vwap >= -0.5 else -1.0
        poc_alignment = 0.0
        if poc and poc > 0:
            distance_poc = ((current_price - poc) / poc) * 100
            poc_alignment = 1.0 if distance_poc >= 0.5 else 0.5 if distance_poc >= 0 else 0.0 if distance_poc >= -0.5 else -1.0
        if spread_pct <= 0.10:
            spread_quality = 1.0
        elif spread_pct <= 0.25:
            spread_quality = 0.8
        elif spread_pct <= 0.50:
            spread_quality = 0.6
        elif spread_pct <= 1.00:
            spread_quality = 0.3
        else:
            spread_quality = 0.0
        recent_high = hist["High"].tail(10).max()
        recent_low = hist["Low"].tail(10).min()
        range_size = recent_high - recent_low
        position_in_range = (current_price - recent_low) / range_size if range_size > 0 else 0.5
        breakout_pressure = position_in_range
        breakout_pressure = clamp(breakout_pressure, 0.0, 1.0)

        score = 50.0
        directional_flow = flow
        score += clamp(directional_flow, -1, 1) * 15
        if volume_acceleration >= 2.0:
            score += 10
        elif volume_acceleration >= 1.5:
            score += 7
        elif volume_acceleration >= 1.2:
            score += 4
        elif volume_acceleration < 0.7:
            score -= 5
        directional_momentum = momentum_pct
        if directional_momentum >= 1.0:
            score += 10
        elif directional_momentum >= 0.5:
            score += 7
        elif directional_momentum >= 0.2:
            score += 4
        elif directional_momentum < -0.5:
            score -= 10
        elif directional_momentum < -0.2:
            score -= 5
        score += (persistence - 0.5) * 20
        score += vwap_alignment * 7
        score += poc_alignment * 5
        score += spread_quality * 5
        score += breakout_pressure * 8
        score = clamp(score, 0, 100)
        label = "Strong" if score >= 75 else "Supportive" if score >= 60 else "Neutral" if score >= 40 else "Weak"
        return {
            "score": round(score, 1), "label": label,
            "flow": round(flow, 3),
            "volume_acceleration": round(volume_acceleration, 2),
            "momentum_pct": round(momentum_pct, 2),
            "persistence": round(persistence, 2),
            "vwap_alignment": round(vwap_alignment, 2),
            "poc_alignment": round(poc_alignment, 2),
            "spread_quality": round(spread_quality, 2),
            "breakout_pressure": round(breakout_pressure, 2),
            "bars": len(hist)
        }
    except Exception as e:
        if verbose:
            print(f"     ⚠️ Synthetic L2 indisponible: {e}", flush=True)
        return neutral_result

def calculate_institutional_interest(info, price, vol_ratio, gap, direction):
    score = 0
    details = {}
    raw_held = info.get("heldPercentInstitutions")
    held_missing = raw_held is None
    held = 0.5 if held_missing else raw_held
    short_ratio = info.get("shortRatio", 0) or 0
    sma50 = info.get("fiftyDayAverage", 0)
    details["held"] = held
    details["held_missing"] = held_missing
    details["short_ratio"] = short_ratio
    details["vol_ratio"] = vol_ratio
    details["sma50"] = sma50
    details["price"] = price
    details["gap"] = gap
    details["direction"] = direction
    if held >= 0.6:
        score += 2
    elif held >= 0.4:
        score += 1
    if short_ratio > 3 and direction == "LONG" and gap > 3:
        score += 2
    if vol_ratio > 2 and sma50 and price > sma50:
        score += 2
    elif vol_ratio > 1.5 and sma50 and price > sma50:
        score += 1
        score += 1
    score = min(score, 10)
    if held_missing:
        score = max(score, 5)
    details["total"] = score
    return score, details

def _clean_bias(value):
    return str(value).replace("⚪ ", "").replace("🟢 ", "").replace("🔴 ", "").strip()


def _relative_strength_vs_xic(ticker):
    """RS20/RS5 en points de pourcentage, clôtures ajustées et dates communes.
    Exclut toute séance incomplète; auto_adjust=True évite le double ajustement.
    """
    global _RS_BENCHMARK_CACHE
    if ticker in _RS_CACHE:
        return _RS_CACHE[ticker]
    try:
        if _RS_BENCHMARK_CACHE is None:
            b = yf.Ticker(RS_CONFIG["benchmark"], session=HTTP_SESSION).history(
                period="3mo", interval="1d", auto_adjust=True)
            if b is None or b.empty:
                _RS_BENCHMARK_CACHE = pd.DataFrame()
            else:
                _RS_BENCHMARK_CACHE = b[["Close"]].rename(columns={"Close":"benchmark"})
        bench = _RS_BENCHMARK_CACHE
        if bench is None or bench.empty:
            result = {"rs20": None, "rs5": None, "rs_date": None, "rs_valid": False}
        else:
            h = yf.Ticker(ticker, session=HTTP_SESSION).history(period="3mo", interval="1d", auto_adjust=True)
            if h is None or h.empty:
                result = {"rs20": None, "rs5": None, "rs_date": None, "rs_valid": False}
            else:
                stock = h[["Close"]].rename(columns={"Close":"stock"})
                # Le daily bar de la séance courante est incomplet pendant l'intraday.
                today_et = datetime.now(MONTREAL_TZ).date()
                stock = stock[[idx.date() < today_et for idx in stock.index]]
                bench_complete = bench[[idx.date() < today_et for idx in bench.index]]
                aligned = stock.join(bench_complete, how="inner").dropna()
                aligned = aligned[(aligned["stock"] > 0) & (aligned["benchmark"] > 0)]
                # 21 clôtures communes = rendement sur 20 intervalles; 6 = 5 intervalles.
                if len(aligned) < 21:
                    result = {"rs20": None, "rs5": None, "rs_date": str(aligned.index[-1].date()) if len(aligned) else None, "rs_valid": False}
                else:
                    r20_stock = (aligned.stock.iloc[-1] / aligned.stock.iloc[-21] - 1) * 100
                    r20_bench = (aligned.benchmark.iloc[-1] / aligned.benchmark.iloc[-21] - 1) * 100
                    r5_stock = (aligned.stock.iloc[-1] / aligned.stock.iloc[-6] - 1) * 100
                    r5_bench = (aligned.benchmark.iloc[-1] / aligned.benchmark.iloc[-6] - 1) * 100
                    result = {"rs20": round(float(r20_stock-r20_bench), 3),
                              "rs5": round(float(r5_stock-r5_bench), 3),
                              "rs_date": str(aligned.index[-1].date()), "rs_valid": True}
        _RS_CACHE[ticker] = result
        return result
    except Exception as exc:
        print(f"  ⚠️ RS indisponible pour {ticker}: {type(exc).__name__}: {exc}", flush=True)
        result = {"rs20": None, "rs5": None, "rs_date": None, "rs_valid": False}
        _RS_CACHE[ticker] = result
        return result


def _green_count_for_conviction(direction, gap, vol_ratio, vwap, entry_price,
                                inst_interest, poc, synthetic_l2_score,
                                is_inverse_etf=False, is_inverse_1x=False):
    if not is_inverse_etf:
        return count_green_criteria({"direction": direction, "gap": gap, "vol_ratio": vol_ratio,
            "vwap": vwap, "price": entry_price, "inst_interest": inst_interest,
            "poc": poc, "synthetic_l2_score": synthetic_l2_score})
    green = 0
    gap_threshold = 1.5 if is_inverse_1x else 2.0
    if gap >= gap_threshold and vol_ratio >= 1.5: green += 1
    if vwap is not None and vwap > 0 and abs(entry_price-vwap)/vwap <= 0.005: green += 1
    if inst_interest >= 7: green += 1
    if poc is not None and entry_price >= poc*0.99: green += 1
    if synthetic_l2_score >= SYNTHETIC_L2_CONFIG["strong_threshold"]: green += 1
    return green


def count_green_criteria(data):
    """Compte les 5 critères verts existants, sans appliquer le biais de marché."""
    gap = data["gap"]
    vol_ratio = data["vol_ratio"]
    vwap = data.get("vwap")
    entry_price = data["price"]
    inst_interest = data["inst_interest"]
    poc = data.get("poc")
    synthetic_l2_score = data.get("synthetic_l2_score", 50)

    green_count = 0
    if gap >= 3.0 and vol_ratio >= 1.5:
        green_count += 1
    if vwap is not None and abs(entry_price - vwap) / vwap <= 0.005:
        green_count += 1
    if inst_interest >= 7:
        green_count += 1
    if poc is not None and entry_price >= poc * 0.99:
        green_count += 1
    if synthetic_l2_score >= SYNTHETIC_L2_CONFIG["strong_threshold"]:
        green_count += 1
    return green_count


def calculate_conviction(direction, gap, vol_ratio, vwap, entry_price, inst_interest,
                          market_bias, poc=None, synthetic_l2_score=50,
                          is_inverse_etf=False, is_inverse_1x=False,
                          rs20=None, rs5=None, rs_valid=False):
    bias = _clean_bias(market_bias)
    green_count = _green_count_for_conviction(direction, gap, vol_ratio, vwap,
        entry_price, inst_interest, poc, synthetic_l2_score,
        is_inverse_etf=is_inverse_etf, is_inverse_1x=is_inverse_1x)
    if is_inverse_etf and bias == "Risk-off":
        if green_count >= 4: return "High", "🟢"
        if green_count >= 3: return "Moderate", "🔵"
        return "Low", "🟡"
    if bias == "Risk-off":
        # En marché baissier, une action doit démontrer une surperformance
        # mesurée sur les deux horizons; RS manquante = aucune promotion.
        if not rs_valid or rs20 is None or rs5 is None:
            return "Low", "🟡"
        if rs20 >= RS_CONFIG["min_rs20"] and rs5 >= RS_CONFIG["min_rs5"]:
            if green_count >= 5 and rs20 >= RS_CONFIG["high_rs20"]: return "High", "🟢"
            if green_count >= 4: return "Moderate", "🔵"
        return "Low", "🟡"
    if green_count >= 4 and bias in ["Neutral", "Risk-on"]: return "High", "🟢"
    if green_count >= 3 and bias in ["Neutral", "Risk-on"]: return "Moderate", "🔵"
    return "Low", "🟡"

def get_verdict(confidence):
    if confidence >= 8.5:
        return "Strong", "🟢"
    elif confidence >= 7.5:
        return "Favorable", "🔵"
    else:
        return "Mixed", "🟡"

def l2_confirmation_bonus(l2_score):
    if l2_score >= SYNTHETIC_L2_CONFIG["strong_threshold"]:
        return SYNTHETIC_L2_CONFIG["bonus_strong"]
    elif l2_score >= SYNTHETIC_L2_CONFIG["supportive_threshold"]:
        return SYNTHETIC_L2_CONFIG["bonus_supportive"]
    elif l2_score >= SYNTHETIC_L2_CONFIG["neutral_threshold"]:
        return 0.0
    elif l2_score >= SYNTHETIC_L2_CONFIG["weak_threshold"]:
        return SYNTHETIC_L2_CONFIG["penalty_weak"]
    else:
        return SYNTHETIC_L2_CONFIG["penalty_bad"]

def calculate_priority_score(data, market_bias, is_etf=False):
    verdict_text = get_verdict(data["confidence"])[0]
    verdict_map = {"Strong": 3, "Favorable": 2, "Mixed": 1}
    v_score = verdict_map.get(verdict_text, 1)

    l2_score = data.get("synthetic_l2_score", 50)
    conv_label, _ = calculate_conviction(
        data["direction"], data["gap"], data["vol_ratio"],
        data.get("vwap"), data["price"], data["inst_interest"],
        market_bias, data.get("poc"), l2_score,
        data.get("is_inverse_etf", False), data.get("is_inverse_1x", False),
        data.get("rs20"), data.get("rs5"), data.get("rs_valid", False)
    )
    conv_map = {"High": 3, "Moderate": 2, "Low": 1}
    c_score = conv_map.get(conv_label, 1)

    max_score = 7 if not is_etf else 5
    q_score = data["score"] / max_score
    gap_score = min(abs(data["gap"]), 10.0) / 10.0

    vwap_score = 0.0
    if data.get("vwap") is not None and data["vwap"] > 0:
        diff_pct = abs(data["price"] - data["vwap"]) / data["vwap"] * 100
        vwap_score = max(0.0, 1.0 - diff_pct / 5.0)

    bias_score = 0.0
    clean_bias = market_bias.replace("⚪ ", "").replace("🟢 ", "").replace("🔴 ", "").strip()
    if clean_bias == "Risk-on":
        bias_score = 0.5
    elif clean_bias == "Risk-off":
        bias_score = -0.5

    l2_component = l2_confirmation_bonus(l2_score)

    total = (v_score * 2.5) + (c_score * 2.5) + (q_score * 2.0) + (gap_score * 1.5) + (vwap_score * 1.5) + bias_score + l2_component

    rvol = data.get("rvol_intraday")
    rvol_adj = 0.0
    if rvol is not None and INTRADAY_FILTERS.get("rvol_enabled", True):
        if rvol >= INTRADAY_FILTERS["rvol_strong_threshold"]:
            rvol_adj = INTRADAY_FILTERS["rvol_bonus_strong"]
        elif rvol >= INTRADAY_FILTERS["rvol_moderate_threshold"]:
            rvol_adj = INTRADAY_FILTERS["rvol_bonus_moderate"]
        elif rvol < INTRADAY_FILTERS["rvol_weak_threshold"]:
            rvol_adj = INTRADAY_FILTERS["rvol_penalty_weak"]

    total += rvol_adj
    return round(total, 2)

def get_market_cap_category(ticker, info=None):
    try:
        if info is None:
            info = yf.Ticker(ticker).info
        mc = info.get("marketCap", 0)
        if mc == 0:
            return "N/A"
        if mc < 300_000_000:
            return "Micro Cap"
        if mc < 2_000_000_000:
            return "Small Cap"
        if mc < 10_000_000_000:
            return "Mid Cap"
        if mc < 200_000_000_000:
            return "Large Cap"
        return "Mega Cap"
    except:
        return "N/A"

def _quote_age_minutes(info):
    """v4.5 — âge de la cote Yahoo en minutes (regularMarketTime), None si inconnu."""
    ts = info.get("regularMarketTime")
    if not ts:
        return None
    try:
        epoch = float(ts) if isinstance(ts, (int, float)) else ts.timestamp()
        return max(0.0, (time.time() - epoch) / 60.0)
    except Exception:
        return None

def get_exchange(info):
    ex = info.get("exchange", "")
    map_ex = {"TOR": "TMX", "TSX": "TMX", "TSXV": "TSXV", "CNQ": "CSE", "V": "TSXV"}
    return map_ex.get(ex, ex if ex else "TMX")

def calculate_rsi(prices, period=14):
    delta = prices.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = -delta.where(delta < 0, 0).rolling(period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi.iloc[-1] if len(rsi) > 0 else None

def get_confidence_score(score, vol_ratio, gap, cap_category):
    conf = 5.0
    conf += min(score * 0.4, 2.0)
    conf += min(vol_ratio * 0.3, 1.5)
    if abs(gap) > 10:
        conf += 0.5
    if cap_category in ["Large Cap", "Mega Cap"]:
        conf += 0.5
    return min(round(conf, 1), 10.0)

def calculate_atr_pct_from_ohlc(high, low, close, period=14):
    try:
        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr_series = tr.rolling(period).mean().dropna()
        if len(atr_series) == 0:
            return None
        last_close = close.iloc[-1]
        if not last_close or last_close <= 0:
            return None
        return float(atr_series.iloc[-1] / last_close * 100)
    except Exception:
        return None

def _prior_day_hl_from_daily(hist):
    if hist is None or len(hist) < 2:
        return None, None
    try:
        today = datetime.now(MONTREAL_TZ).date()
        last_bar_date = hist.index[-1].date() if hasattr(hist.index[-1], "date") else None
        idx = -2 if last_bar_date == today else -1
        if abs(idx) > len(hist):
            return None, None
        return float(hist["High"].iloc[idx]), float(hist["Low"].iloc[idx])
    except Exception:
        return None, None

def get_daily_context(ticker, period=14, verbose=False):
    try:
        hist = yf.Ticker(ticker, session=HTTP_SESSION).history(period="2mo", interval="1d")
        if hist is None or hist.empty or len(hist) < period + 1:
            _note_error("hist_daily")
            return None
        atr_pct = calculate_atr_pct_from_ohlc(
            hist["High"].astype(float), hist["Low"].astype(float), hist["Close"].astype(float), period
        )
        prior_high, prior_low = _prior_day_hl_from_daily(hist)
        return {"atr_pct": atr_pct, "prior_high": prior_high, "prior_low": prior_low}
    except Exception as e:
        _note_error("hist_daily")
        if verbose:
            print(f"     ⚠️ Contexte daily indisponible pour {ticker}: {e}", flush=True)
        return None

def estimate_tp_pct_from_atr(atr_pct, gap, score, tp_mult_adj):
    if atr_pct is None or atr_pct <= 0:
        return None
    if abs(gap) >= 20:
        k_gap = 2.2
    elif abs(gap) >= 10:
        k_gap = 1.6
    else:
        k_gap = 1.1
    quality_adj = clamp(1 + 0.05 * (score - 4), 0.7, 1.3)
    return atr_pct * k_gap * quality_adj * tp_mult_adj

def estimate_tp_pct_fallback(gap, score, tp_mult_adj):
    if abs(gap) >= 20:
        tp_brut = 2.0 + (score - 4) * 0.6
    elif abs(gap) >= 10:
        tp_brut = 1.5 + (score - 4) * 0.4
    else:
        tp_brut = 0.5 + (score - 4) * 0.2
    return tp_brut * tp_mult_adj

def get_min_rr_for_regime(regime):
    regime_name = regime.get("regime", "Unknown")
    table = REGIME_CONFIG.get("min_rr_by_regime", {})
    return table.get(regime_name, REGIME_CONFIG.get("min_rr_default", 2.0))


def get_effective_min_rr(regime, slot_min=None):
    """R/R du régime, sauf au créneau explicite de 15:00 (1,2:1)."""
    if slot_min == 15 * 60:
        return 1.2
    return float(get_min_rr_for_regime(regime))


def calculate_horizon_cap_pct(atr_daily_pct, session, analysis_now=None, slot_min=None):
    """Plafond de mouvement restant selon l'ATR daily et le temps réellement disponible.

    Retourne (plafond_pct, horizon_effectif_min). None comme plafond signifie
    ATR absent/invalide; l'appelant conserve alors le TP legacy.
    """
    if analysis_now is None:
        analysis_now = datetime.now(MONTREAL_TZ)
    if analysis_now.tzinfo is None:
        analysis_now = MONTREAL_TZ.localize(analysis_now)
    now_min = analysis_now.hour * 60 + analysis_now.minute + analysis_now.second / 60.0
    if session == "morning":
        # Chaque scan AM dispose de 90 minutes au maximum, avec échéance
        # plafonnée à 12:15 ET pour éviter de prolonger dans la Dead Zone.
        scan_start_min = float(slot_min) if slot_min is not None else now_min
        cutoff_min = min(scan_start_min + 90.0, 12 * 60 + 15)
    else:
        cutoff_min = 15 * 60 + 55
    horizon_min = cutoff_min - now_min - 0.5  # latence manuelle
    if horizon_min <= 0:
        return 0.0, horizon_min
    try:
        atr = float(atr_daily_pct)
    except (TypeError, ValueError):
        return None, horizon_min
    if not (atr > 0 and atr < float("inf")):
        return None, horizon_min
    return atr * 0.7 * (horizon_min / 390.0) ** 0.5, horizon_min


TP_TICK_SIZE_CAD = 0.01  # Tous les tickers de cet univers sont cotés au-dessus de 0,50 CAD.


def _tp_buffer_pct(entry, spread_pct):
    # Deux ticks canadiens, convertis en pourcentage du prix d'entrée.
    two_ticks_pct = (2.0 * TP_TICK_SIZE_CAD / float(entry)) * 100.0 if entry > 0 else 0.0
    return max(float(spread_pct or 0.0), two_ticks_pct), two_ticks_pct


def _tp_obstacle_diagnostic(entry, candidates, spread_pct, min_rr):
    """Mesures du premier obstacle pour les diagnostics JSON de rejet TP."""
    buffer_pct, two_ticks_pct = _tp_buffer_pct(entry, spread_pct)
    structural = candidates.get("structural", []) if isinstance(candidates, dict) else []
    above = [(float(level), label) for level, label in structural
             if level is not None and float(level) > entry]
    if not above:
        return {"obstacle_level": None, "obstacle_source": None,
                "obstacle_distance_pct": None, "obstacle_tp_net_pct": None,
                "buffer_pct": buffer_pct, "two_ticks_pct": two_ticks_pct,
                "sl_max_obstacle_pct": None}
    level, label = min(above, key=lambda item: item[0])
    raw_dist = (level - entry) / entry * 100.0
    net_dist = raw_dist - buffer_pct
    return {"obstacle_level": level, "obstacle_source": label,
            "obstacle_distance_pct": raw_dist, "obstacle_tp_net_pct": net_dist,
            "buffer_pct": buffer_pct, "two_ticks_pct": two_ticks_pct,
            "sl_max_obstacle_pct": (net_dist / min_rr if min_rr > 0 else None)}


def _tp_rejection_reason(entry, sl_pct, min_rr, horizon_cap_pct, max_rr,
                         candidates, spread_pct):
    """Classe un rejet TP selon les causes demandées, sans modifier les niveaux."""
    floor_pct = sl_pct * min_rr
    upper_pct = min(float(horizon_cap_pct), 8.0) if horizon_cap_pct is not None else None
    if max_rr is not None:
        upper_pct = min(upper_pct, sl_pct * max_rr) if upper_pct is not None else None
    metrics = _tp_obstacle_diagnostic(entry, candidates, spread_pct, min_rr)
    if metrics.get("obstacle_level") is not None and upper_pct is not None:
        net = metrics["obstacle_tp_net_pct"]
        if net < floor_pct - 1e-9:
            return ("Premier obstacle trop proche: distance TP nette inférieure au plancher R/R", metrics)
        if net > upper_pct + 1e-9:
            return ("Premier obstacle trop loin: distance TP nette supérieure au plafond admissible", metrics)
    if upper_pct is not None and not (floor_pct <= upper_pct + 1e-9):
        return ("Aucun TP réaliste: fenêtre d'acceptation vide", metrics)
    return ("Aucun TP réaliste dans la fenêtre d'acceptation", metrics)

def adjust_risk_with_factors(base_tp_pct, spread_pct, vol_ratio, cap_category, gap, held_pct):
    tp_pct = base_tp_pct
    trail_adj = 0.0
    if vol_ratio > 2.0:
        tp_pct += 0.5
    if cap_category in ["Micro Cap", "Small Cap"]:
        tp_pct += 1.0
    if abs(gap) > 10:
        tp_pct += 0.5
    if held_pct >= 0.6:
        tp_pct -= 0.5
        trail_adj -= 0.5
    elif held_pct <= 0.2:
        tp_pct += 1.0
        trail_adj += 1.0
    tp_pct = max(0.5, min(tp_pct, 8.0))
    return round(tp_pct, 2), round(trail_adj, 2)

def compute_coherent_trailing(base_trail, trail_adj, sl_final):
    trail = base_trail + trail_adj
    trail = max(1.0, min(trail, 6.0))
    trail = min(trail, sl_final * 0.9)
    trail = max(trail, 0.3)
    return round(trail, 2)

def fetch_intraday_structure(ticker, period=None, interval=None):
    if not TECH_STRUCTURE_CONFIG.get("enabled", True):
        return None
    try:
        period = period or TECH_STRUCTURE_CONFIG["intraday_period"]
        interval = interval or TECH_STRUCTURE_CONFIG["intraday_interval"]
        hist = yf.Ticker(ticker, session=HTTP_SESSION).history(
            period=period, interval=interval, prepost=False, auto_adjust=False
        )
        if hist is None or hist.empty:
            _note_error("hist_5m")
            return None
        required = ["Open", "High", "Low", "Close", "Volume"]
        if not all(c in hist.columns for c in required):
            return None
        hist = hist.dropna(subset=required).copy()
        if hist.empty:
            return None
        try:
            hist = hist.between_time("09:30", "16:00")
        except Exception:
            pass
        return hist.tail(TECH_STRUCTURE_CONFIG["lookback_bars"])
    except Exception:
        _note_error("hist_5m")
        return None

def _intraday_atr(hist, period=14):
    if hist is None or len(hist) < period + 1:
        return None
    try:
        h = hist["High"].astype(float)
        l = hist["Low"].astype(float)
        c = hist["Close"].astype(float)
        tr = pd.concat([(h-l), (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
        atr = tr.rolling(period).mean().dropna()
        return float(atr.iloc[-1]) if len(atr) else None
    except Exception:
        return None

def detect_setup_structure(hist, price, direction, gap, vwap=None, poc=None):
    """Détecte exclusivement une structure de continuation haussière LONG."""
    if hist is None or len(hist) < 10 or price <= 0:
        return None
    look = hist.tail(TECH_STRUCTURE_CONFIG.get("lookback_bars", 48))
    high_n = float(look["High"].tail(20).max())
    low_n = float(look["Low"].tail(20).min())
    high_10 = float(look["High"].tail(10).max())
    recent_low = float(look["Low"].tail(6).min())
    atr = _intraday_atr(look)
    if atr is None or atr <= 0:
        return None

    tol = TECH_STRUCTURE_CONFIG.get("breakout_tolerance_pct", 0.35) / 100.0
    sr_tol = TECH_STRUCTURE_CONFIG.get("support_resistance_tolerance_pct", 0.50) / 100.0

    if price >= high_10 * (1 - tol):
        setup_type = "BREAKOUT"
        structure = min(high_10, recent_low if recent_low < price else high_10)
        invalidation = recent_low
    elif vwap and price >= vwap and abs(price-vwap)/price <= sr_tol:
        setup_type = "PULLBACK / CONTINUATION"
        invalidation = recent_low
        structure = vwap
    elif poc and price >= poc and abs(price-poc)/price <= sr_tol:
        setup_type = "SUPPORT / CONTINUATION"
        invalidation = recent_low
        structure = poc
    else:
        setup_type = "GAP CONTINUATION"
        invalidation = recent_low
        structure = low_n
    return {
        "setup_type": setup_type,
        "structure_level": float(structure),
        "invalidation_level": float(invalidation),
        "recent_high": high_n,
        "recent_low": low_n,
        "atr": atr,
    }

def calculate_structural_sl(entry, direction, structure, regime_sl_mult=1.0):
    if not structure or entry <= 0:
        return None
    invalidation = structure.get("invalidation_level")
    atr = structure.get("atr")
    if invalidation is None or atr is None or atr <= 0:
        return None

    buffer = atr * float(TECH_STRUCTURE_CONFIG.get("structure_buffer_atr", 0.35)) * regime_sl_mult

    raw_stop = float(invalidation) - buffer

    min_sl_pct = float(TECH_STRUCTURE_CONFIG.get("min_sl_pct", 0.35))
    min_sl_atr = float(TECH_STRUCTURE_CONFIG.get("min_sl_atr", 0.55))
    min_dist_price_pct = entry * min_sl_pct / 100.0
    min_dist_price_atr = atr * min_sl_atr
    min_dist = max(min_dist_price_pct, min_dist_price_atr)

    stop = min(raw_stop, entry - min_dist)
    if stop <= 0 or stop >= entry:
        return None

    sl_dist = abs(entry - stop)
    sl_pct = sl_dist / entry * 100.0
    sl_atr = sl_dist / atr
    return {
        "sl_price": round(stop, 4),
        "sl_pct": sl_pct,
        "sl_atr": sl_atr,
        "buffer": buffer,
        "widened": abs(stop - raw_stop) > 1e-6,
    }

def validate_sl_bounds_only(structural_sl):
    if not structural_sl:
        return None
    sl_pct = float(structural_sl["sl_pct"])
    sl_atr = structural_sl.get("sl_atr")
    max_sl = float(TECH_STRUCTURE_CONFIG.get("max_sl_pct", 3.00))
    max_atr = float(TECH_STRUCTURE_CONFIG.get("max_sl_atr", 3.00))
    if sl_pct > max_sl:
        return None
    if sl_atr is not None and sl_atr > max_atr:
        return None
    return round(sl_pct, 2)

def _build_tp_candidates(entry, direction, vwap, poc, structure_hist,
                         structure, daily_ctx):
    """Construit les obstacles structurels LONG et les aimants séparément.

    Les niveaux bas (PriorLow, ORB-Low, SwingLow) ne sont jamais des TP.
    """
    structural = []
    magnets = []
    if daily_ctx and daily_ctx.get("prior_high"):
        structural.append((float(daily_ctx["prior_high"]), "PriorHigh"))
    if structure_hist is not None and len(structure_hist) >= 6:
        try:
            orb = structure_hist.head(6)
            structural.append((float(orb["High"].max()), "ORB-High"))
        except Exception:
            pass
    if structure:
        for key, label in (("recent_high", "SwingHigh"), ("structure_level", "Structure")):
            value = structure.get(key)
            if value:
                structural.append((float(value), label))

    if vwap and vwap > 0:
        magnets.append((float(vwap), "VWAP"))
    if poc and poc > 0:
        magnets.append((float(poc), "POC"))
    for delta in (0.10, 0.25, 0.50, 1.00, 5.00, 10.00):
        level = round(entry / delta) * delta
        if level <= entry:
            level += delta
        if level > 0:
            magnets.append((float(level), f"Round{delta:.2f}"))

    return {"structural": structural, "magnets": magnets}

def _compute_structural_tp_legacy(entry, sl_price, direction, atr_tp_pct, candidates,
                          min_rr, lower_mult=0.25, upper_mult=1.20,
                          max_rr=None, verbose=False):
    if atr_tp_pct is None or atr_tp_pct <= 0 or entry <= 0 or sl_price <= 0:
        return None, None
    if not candidates:
        return None, None

    sl_pct = abs(entry - sl_price) / entry * 100
    if sl_pct <= 0:
        return None, None

    ref_lo = atr_tp_pct * lower_mult
    ref_hi = atr_tp_pct * upper_mult
    min_dist_pct_rr = sl_pct * min_rr
    max_dist_pct = 8.0

    effective_min_dist_pct = min_dist_pct_rr

    max_dist_pct_rr_cap = None
    if max_rr is not None:
        max_dist_pct_rr_cap = sl_pct * max_rr

    lower_bound = max(effective_min_dist_pct, ref_lo)
    upper_bound = ref_hi
    if max_dist_pct_rr_cap is not None:
        upper_bound = min(upper_bound, max_dist_pct_rr_cap)
    upper_bound = min(upper_bound, max_dist_pct)
    constraints_disjoint = lower_bound > upper_bound

    valid = []
    for price, label in candidates:
        if price is None or price <= 0:
            continue
        if price <= entry:
            continue
        dist_pct = (price - entry) / entry * 100

        if dist_pct < effective_min_dist_pct:
            continue
        if dist_pct > max_dist_pct:
            continue
        if max_dist_pct_rr_cap is not None and dist_pct > max_dist_pct_rr_cap:
            continue
        if not (ref_lo <= dist_pct <= ref_hi):
            continue

        valid.append((price, label, dist_pct))

    fallback_used = False
    if not valid and constraints_disjoint:
        fallback_used = True
        for price, label in candidates:
            if price is None or price <= 0:
                continue
            if price <= entry:
                continue
            dist_pct = (price - entry) / entry * 100

            if dist_pct < effective_min_dist_pct:
                continue
            if dist_pct > max_dist_pct:
                continue
            if max_dist_pct_rr_cap is not None and dist_pct > max_dist_pct_rr_cap:
                continue
            valid.append((price, label, dist_pct))

    if not valid:
        if verbose:
            if constraints_disjoint:
                print(
                    f"     ❌ Contraintes R/R et fenêtre ATR disjointes même après fallback — "
                    f"setup structurellement infaisable "
                    f"(plancher effectif {lower_bound:.2f}% > "
                    f"plafond effectif {upper_bound:.2f}% ; "
                    f"SL {sl_pct:.2f}%, min R/R {min_rr:.1f}:1"
                    + (f", plafond R/R {max_rr:.1f}:1" if max_rr is not None else "")
                    + ")",
                    flush=True
                )
            else:
                constraint_msg = f"R/R ≥ {min_rr:.1f}:1 (SL {sl_pct:.2f}%)"
                extra = ""
                if max_dist_pct_rr_cap is not None:
                    extra = f" | plafond R/R {max_rr:.1f}:1 ({max_dist_pct_rr_cap:.2f}%)"
                print(
                    f"     ❌ Aucun TP structurel dans [{ref_lo:.2f}%, {ref_hi:.2f}%] "
                    f"avec {constraint_msg}{extra}",
                    flush=True
                )
        return None, None

    if fallback_used and verbose:
        print(
            f"     ⚠️ Fenêtre ATR/plafond R/R disjoints — fallback: R/R min conservé, "
            f"plancher ATR relâché", flush=True
        )

    # Parmi les objectifs structurels admissibles, privilégier le plus proche
    # de l'entrée afin de favoriser un TP intraday plus atteignable.
    valid.sort(key=lambda x: x[2])
    best_price, best_label, best_dist = valid[0]
    return round(best_dist, 2), best_label

def compute_structural_tp(entry, sl_price, direction, atr_tp_pct, candidates,
                          min_rr, lower_mult=0.25, upper_mult=1.20,
                          max_rr=None, verbose=False, horizon_cap_pct=None,
                          spread_pct=0.0):
    """TP LONG unique: premier obstacle, aimant, puis HorizonCap.

    Si l'ATR daily est indisponible (horizon_cap_pct=None), conserve le calcul
    TP antérieur comme fallback, avec uniquement les niveaux LONG autorisés.
    """
    if entry <= 0 or sl_price <= 0 or direction != "LONG":
        return None, None
    sl_pct = abs(entry - sl_price) / entry * 100.0
    if sl_pct <= 0:
        return None, None

    # Fallback explicitement conservé si l'ATR daily ne permet pas le cap.
    if horizon_cap_pct is None:
        legacy_candidates = []
        if isinstance(candidates, dict):
            legacy_candidates = list(candidates.get("structural", [])) + list(candidates.get("magnets", []))
        else:
            legacy_candidates = list(candidates or [])
        return _compute_structural_tp_legacy(
            entry, sl_price, direction, atr_tp_pct, legacy_candidates,
            min_rr, lower_mult=lower_mult, upper_mult=upper_mult,
            max_rr=max_rr, verbose=verbose
        )

    if horizon_cap_pct <= 0:
        return None, None

    floor_pct = sl_pct * float(min_rr)
    upper_pct = min(float(horizon_cap_pct), 8.0)
    if max_rr is not None:
        upper_pct = min(upper_pct, sl_pct * float(max_rr))
    buffer_pct, two_ticks_pct = _tp_buffer_pct(entry, spread_pct)

    if isinstance(candidates, dict):
        structural = candidates.get("structural", [])
        magnets = candidates.get("magnets", [])
    else:
        # Compatibility for callers passing the former flat list.
        structural = [(p, label) for p, label in (candidates or [])
                      if label in ("PriorHigh", "ORB-High", "SwingHigh", "Structure")]
        magnets = [(p, label) for p, label in (candidates or [])
                   if label in ("VWAP", "POC") or str(label).startswith("Round")]

    obstacles = []
    for level, label in structural:
        if level is not None and float(level) > entry:
            raw_dist = (float(level) - entry) / entry * 100.0
            tp_dist = raw_dist - buffer_pct
            obstacles.append((raw_dist, tp_dist, float(level), label))

    if obstacles:
        # Premier obstacle au-dessus de l'entrée, sans jamais sauter au suivant.
        raw_dist, tp_dist, level, label = min(obstacles, key=lambda item: item[0])
        sl_max_obstacle = tp_dist / float(min_rr) if tp_dist > 0 else 0.0
        if tp_dist < floor_pct - 1e-9:
            if verbose:
                print(
                    f"     ❌ Obstacle trop proche: {label} à {level:.4f}; "
                    f"TP net {tp_dist:.2f}% < plancher {floor_pct:.2f}% "
                    f"(buffer {buffer_pct:.3f}% = spread {spread_pct:.3f}% / 2 ticks {two_ticks_pct:.3f}%).",
                    flush=True
                )
            return None, None
        if tp_dist > upper_pct + 1e-9:
            if verbose:
                print(
                    f"     ❌ Obstacle trop loin: {label} à {level:.4f}; "
                    f"TP net {tp_dist:.2f}% > plafond admissible {upper_pct:.2f}% "
                    f"(horizon {horizon_cap_pct:.2f}%).",
                    flush=True
                )
            return None, None
        if verbose:
            print(
                f"     🎯 Premier obstacle {label} à {level:.4f}; distance brute {raw_dist:.2f}%, "
                f"buffer {buffer_pct:.3f}% → TP {tp_dist:.2f}%.", flush=True
            )
        return round(tp_dist, 2), label

    # Aucun obstacle structurel: chercher le plus proche aimant dans la fenêtre.
    valid_magnets = []
    for level, label in magnets:
        if level is None or float(level) <= entry:
            continue
        dist = (float(level) - entry) / entry * 100.0
        if floor_pct - 1e-9 <= dist <= upper_pct + 1e-9:
            valid_magnets.append((dist, label))
    if valid_magnets:
        dist, label = min(valid_magnets, key=lambda item: item[0])
        if verbose:
            print(f"     🎯 Aucun obstacle structurel; aimant {label} retenu à {dist:.2f}%.", flush=True)
        return round(dist, 2), label

    # En dernier recours, le mouvement mesuré par le plafond d'horizon lui-même.
    if floor_pct - 1e-9 <= horizon_cap_pct <= upper_pct + 1e-9:
        if verbose:
            print(
                f"     🎯 Aucun obstacle/aimant admissible; TP de mouvement mesuré "
                f"HorizonCap à {horizon_cap_pct:.2f}%.", flush=True
            )
        return round(float(horizon_cap_pct), 2), "HorizonCap"

    if verbose:
        print(
            f"     ❌ Aucun TP réaliste dans la fenêtre [{floor_pct:.2f}%, {upper_pct:.2f}%] "
            f"(horizon {horizon_cap_pct:.2f}%, min R/R {min_rr:.1f}:1).",
            flush=True
        )
    return None, None

def calculate_intraday_rvol_from_hist(hist):
    if hist is None or hist.empty or not isinstance(hist.index, pd.DatetimeIndex):
        return None
    try:
        h = hist.copy()
        try:
            h = h.between_time("09:30", "16:00")
        except Exception:
            pass
        if h.empty:
            return None
        h["date"] = h.index.date
        dates = sorted(h["date"].unique())
        if len(dates) < 2:
            return None

        today = dates[-1]
        today_bars = h[h["date"] == today]
        if today_bars.empty:
            return None

        cutoff = today_bars.index[-1].time()
        today_vol = float(today_bars["Volume"].sum())

        if today_vol <= 0:
            return None

        prior_vols = []
        for d in dates[:-1]:
            day_bars = h[h["date"] == d]
            before = day_bars[day_bars.index.time <= cutoff]
            if not before.empty:
                prior_vols.append(float(before["Volume"].sum()))

        if len(prior_vols) < 2:
            return None
        avg_prior = sum(prior_vols) / len(prior_vols)
        if avg_prior <= 0:
            return None
        return today_vol / avg_prior
    except Exception:
        return None

def _log_score_threshold_dossier(ticker, instrument_type, threshold, scope):
    """Logue le dossier technique complet de tout candidat ayant atteint le seuil de score,
    indépendamment de son acceptation finale ou de sa sélection Telegram."""
    score = scope.get("score")
    if not isinstance(score, (int, float)) or score < threshold:
        return

    is_inverse = bool(scope.get("is_inverse_etf", False))
    label = "ETF inversé" if is_inverse else ("ETF classique" if instrument_type == "etf" else "STOCK")
    print(
        f"\\n  🧾 DOSSIER TECHNIQUE — {label} {ticker} — "
        f"SCORE QUALIFIANT {score}/{7 if instrument_type == 'stock' else 5} "
        f"(seuil {threshold})",
        flush=True
    )

    def _fmt_num(value, digits=2):
        return f"{value:.{digits}f}" if isinstance(value, (int, float)) else "N/A"

    rvol = scope.get("rvol")
    vol_ratio = scope.get("vol_ratio", scope.get("vol_signal"))
    print(
        f"     📊 Score: {score}/{7 if instrument_type == 'stock' else 5} | "
        f"Gap: {_fmt_num(scope.get('gap'))}% | Vol: x{_fmt_num(vol_ratio)} | "
        f"RVOL: {'x' + _fmt_num(rvol) if isinstance(rvol, (int, float)) else 'N/A'} | "
        f"Direction: {scope.get('direction', 'N/A')}",
        flush=True
    )
    print(
        f"     🏛️ Inst. Interest: {scope.get('inst_score', scope.get('inst_interest', 'N/A'))}/10 | "
        f"Spread: {_fmt_num(scope.get('spread_pct'))}% | "
        f"Prix/Entrée: {_fmt_num(scope.get('price'))}",
        flush=True
    )

    calib = scope.get("tp_calib_trace") or scope.get("tp_calibration") or {}
    if calib:
        before = calib.get("before")
        after = calib.get("after")
        print(
            f"     🎛️ TP calib: base {_fmt_num(before)}% × "
            f"{_fmt_num(calib.get('mult_regime'))}(régime {calib.get('regime_name', 'N/A')}) × "
            f"{_fmt_num(calib.get('mult_conviction'))}(conv {calib.get('conviction', 'N/A')}) × "
            f"{_fmt_num(calib.get('mult_inst'))}(inst {calib.get('inst_interest', 'N/A')}) "
            f"→ cap {_fmt_num(calib.get('time_cap'))}% "
            f"(ATR titre {_fmt_num(calib.get('atr_pct'))}%) = {_fmt_num(after)}%",
            flush=True
        )
    else:
        print("     🎛️ TP calib: non calculé à l'étape du rejet / indisponible", flush=True)

    sl_pct = scope.get("sl_final", scope.get("sl_pct"))
    tp_pct = scope.get("tp_final", scope.get("tp_pct"))
    min_rr = scope.get("min_rr", scope.get("min_rr_effectif"))
    rr = (tp_pct / sl_pct) if isinstance(tp_pct, (int, float)) and isinstance(sl_pct, (int, float)) and sl_pct > 0 else None
    print(
        f"     🛑 SL: {_fmt_num(sl_pct)}% | TP: {_fmt_num(tp_pct)}% "
        f"| R/R: {_fmt_num(rr)}:1 | R/R min: {_fmt_num(min_rr)}:1 | "
        f"R/R max: {_fmt_num(scope.get('weak_max_rr'))}",
        flush=True
    )
    print(
        f"     🧭 Régime: {scope.get('regime', {}).get('regime', 'N/A') if isinstance(scope.get('regime'), dict) else scope.get('regime', 'N/A')} | "
        f"Conviction préliminaire: {scope.get('conv_label_prelim', 'N/A')} | "
        f"ATR: {_fmt_num(scope.get('atr_pct'))}% | "
        f"VWAP: {_fmt_num(scope.get('vwap'))} | POC: {_fmt_num(scope.get('poc'))} | "
        f"Synthetic L2: {_fmt_num(scope.get('l2_score', scope.get('synthetic_l2_score')))}",
        flush=True
    )

    diagnostic_keys = (
        "entry", "price", "gap", "spread_pct", "vol_ratio", "vol_signal", "rvol",
        "inst_score", "atr_pct", "atr_tp_reference", "tp_ref_adj", "sl_pct",
        "sl_final", "sl_price", "sl_max_horizon", "horizon_cap_pct", "horizon_min",
        "min_rr", "weak_max_rr", "tp_final", "tp_source_label", "tp_candidates",
        "structure", "structural_sl", "tp_calib_trace", "tp_reject_reason",
        "conv_label_prelim", "l2_score", "l2_label", "vwap", "poc",
        "is_inverse_etf", "is_inverse_1x", "aum", "confidence", "setup_type",
        "inst_details", "daily_ctx", "tp_ref", "tp_ref_adj", "trail_adj",
        "float_shares", "beta", "short_ratio", "sma50", "rsi", "sma20",
        "news", "vol_ratio_raw", "vol_signal", "aum_m", "exchange",
        "regime"
    )
    detail = {key: scope.get(key) for key in diagnostic_keys if key in scope}
    print(
        "     🧾 Dossier TP/SL technique: "
        + json.dumps(detail, ensure_ascii=False, default=str, separators=(",", ":")),
        flush=True
    )


def analyze_stock(ticker, regime=None, verbose=True, reject_stats=None, session="morning", slot_min=None):
    if reject_stats is None:
        reject_stats = {}
    if regime is None:
        regime = _default_regime()
    try:
        stock = yf.Ticker(ticker, session=HTTP_SESSION)
        info = stock.info
        time.sleep(random.uniform(0.3, 0.6))
        price = info.get("regularMarketPrice") or info.get("currentPrice")
        if not price:
            if verbose:
                print("  ❌ Données indisponibles (cote absente — limite de débit ?)", flush=True)
            reject_stats["data_missing"] = reject_stats.get("data_missing", 0) + 1
            return None
        if price < PRICE_MIN_STOCKS or price > PRICE_MAX_STOCKS:
            if verbose:
                print(f"  ❌ Prix hors limites ({price})", flush=True)
            reject_stats["price_limits"] = reject_stats.get("price_limits", 0) + 1
            return None
        quote_age = _quote_age_minutes(info)
        rs_data = (_relative_strength_vs_xic(ticker)
                   if _clean_bias(regime.get("bias", "Neutral")) == "Risk-off"
                   else {"rs20": None, "rs5": None, "rs_date": None, "rs_valid": False})
        bid = info.get("bid")
        ask = info.get("ask")
        spread_pct = 0.0
        if bid and ask and bid > 0 and ask > 0:
            mid = (bid + ask) / 2
            spread_pct = ((ask - bid) / mid) * 100
            if spread_pct > MAX_SPREAD_PCT:
                if verbose:
                    print(f"  ❌ Spread {spread_pct:.2f}% > {MAX_SPREAD_PCT}%", flush=True)
                reject_stats["spread"] = reject_stats.get("spread", 0) + 1
                return None
        prev_close = info.get("previousClose")
        if not prev_close or prev_close == 0:
            reject_stats["data_missing"] = reject_stats.get("data_missing", 0) + 1
            return None
        gap = ((price - prev_close) / prev_close) * 100

        gap_min_long = 0.5 + regime.get("gap_min_long_adj", 0.0)

        score = 0
        if gap_min_long <= gap <= 40:
            direction = "LONG"
            score += 1
        else:
            if verbose:
                print(f"  ❌ Gap {gap:.2f}% hors plage (régime: {regime.get('regime')})", flush=True)
            reject_stats["gap"] = reject_stats.get("gap", 0) + 1
            return None


        volume = info.get("volume", 0)
        avg_vol = info.get("averageVolume", volume)
        vol_ratio = volume / avg_vol if avg_vol > 0 else 1

        # v4.5 — R7 : interrupteurs data_robustness.
        vol_point_deferred = bool(ROBUST_CONFIG.get("rvol_for_volume_signals", False))
        free_pts = bool(ROBUST_CONFIG.get("missing_data_gives_point", False))
        if not vol_point_deferred and vol_ratio > 0.0:
            score += 1

        float_shares = info.get("floatShares")
        if float_shares is not None and float_shares < 100_000_000:
            score += 1
        elif float_shares is None:
            reject_stats["na_float"] = reject_stats.get("na_float", 0) + 1
            if free_pts:
                score += 1
        beta = info.get("beta")
        if beta is not None and beta > 0.8:
            score += 1
        elif beta is None:
            reject_stats["na_beta"] = reject_stats.get("na_beta", 0) + 1
            if free_pts:
                score += 1
        short_ratio = info.get("shortRatio")
        if short_ratio is not None and short_ratio > 1.5:
            score += 1
        elif short_ratio is None:
            reject_stats["na_short_ratio"] = reject_stats.get("na_short_ratio", 0) + 1
            if free_pts:
                score += 1
        sma50 = info.get("fiftyDayAverage")
        if sma50:
            if price > sma50:
                score += 1
        # v4.4 — P2 : sortie anticipée. La news ne peut valoir qu'UN point
        # (+1 max) : si score + 1 < minimum, le ticker est perdu d'avance.
        timing_pen = get_timing_penalty()
        effective_score_min = min(7, SCORE_MIN_STOCKS + regime.get("score_min_stock_adj", 0) + timing_pen)
        pending_pts = 1 + (1 if vol_point_deferred else 0)   # news (+1 max) [+ point volume différé]
        if score + pending_pts < effective_score_min:
            if verbose:
                print(f"  📊 Score: {score}/7 (pré-news) < min {effective_score_min} | Gap: {gap:.2f}% | Direction: {direction}", flush=True)
            reject_stats["score"] = reject_stats.get("score", 0) + 1
            return None
        news = get_news_for_ticker(ticker)
        if news:
            for n in news[:3]:
                sent = analyze_sentiment(n["title"])
                if sent >= 1:
                    score += 1
                    break
                elif sent <= -2:
                    score -= 1
                    break

        if score + (1 if vol_point_deferred else 0) < effective_score_min:
            if verbose:
                print(f"  📊 Score: {score}/7 < min {effective_score_min} | Gap: {gap:.2f}% | Direction: {direction}", flush=True)
            reject_stats["score"] = reject_stats.get("score", 0) + 1
            return None

        structure_hist = fetch_intraday_structure(ticker)
        rvol = calculate_intraday_rvol_from_hist(structure_hist) \
               if INTRADAY_FILTERS.get("rvol_enabled", True) else None

        if rvol is not None and rvol <= 0.01:
            rvol = None

        now_min = datetime.now(MONTREAL_TZ).hour * 60 + datetime.now(MONTREAL_TZ).minute
        if rvol is not None and now_min >= INTRADAY_FILTERS.get("rvol_apply_reject_after_min", 660):
            if rvol < INTRADAY_FILTERS.get("rvol_reject_below", 0.5):
                if verbose:
                    print(f"  ❌ RVOL intraday x{rvol:.2f} trop faible — rejet", flush=True)
                reject_stats["rvol"] = reject_stats.get("rvol", 0) + 1
                return None

        vol_signal = vol_ratio
        if vol_point_deferred:
            if rvol is not None and rvol >= INTRADAY_FILTERS.get("rvol_weak_threshold", 0.8):
                score += 1
            vol_signal = rvol if rvol is not None else vol_ratio
            if score < effective_score_min:
                if verbose:
                    print(f"  📊 Score: {score}/7 < min {effective_score_min} (point volume RVOL) | Gap: {gap:.2f}% | Direction: {direction}", flush=True)
                reject_stats["score"] = reject_stats.get("score", 0) + 1
                return None

        if verbose:
            rvol_display = f"x{rvol:.2f}" if rvol is not None else "N/A"
            print(f"  📊 Score: {score}/7 | Gap: {gap:.2f}% | Vol: x{vol_ratio:.2f} | RVOL: {rvol_display} | Direction: {direction}", flush=True)

        inst_score, inst_details = calculate_institutional_interest(info, price, vol_signal, gap, direction)
        if verbose:
            print(f"     🏛️ Inst. Interest: {inst_score}/10", flush=True)

        hist_1m = fetch_intraday_1m(ticker)
        vwap, poc = compute_vwap_poc(hist_1m)
        if vwap is None or poc is None:
            reject_stats["vwap_na"] = reject_stats.get("vwap_na", 0) + 1
            vwap, poc = None, None

        cap_category = get_market_cap_category(ticker, info=info)
        exchange = get_exchange(info)
        confidence = get_confidence_score(score, vol_signal, gap, cap_category)
        held_missing = inst_details.get("held_missing", False)
        held_pct = 0.5 if held_missing else inst_details.get("held", 0.5)

        daily_ctx = get_daily_context(ticker, verbose=verbose)
        atr_pct = daily_ctx.get("atr_pct") if daily_ctx else None

        tp_ref = estimate_tp_pct_from_atr(atr_pct, gap, score, regime.get("tp_mult_adj", 1.0))
        if tp_ref is None:
            tp_ref = estimate_tp_pct_fallback(gap, score, regime.get("tp_mult_adj", 1.0))
            if verbose:
                print(f"     ⚠️ ATR indisponible — référence de distance via gap/score", flush=True)

        structure = detect_setup_structure(structure_hist, price, direction, gap, vwap, poc)
        structural_sl = calculate_structural_sl(
            price, direction, structure, regime_sl_mult=regime.get("sl_mult_adj", 1.0)
        )
        if structural_sl is None:
            _record_tp_sl_diagnostic(ticker, "stock", "SL_STRUCTURE", "SL structurel indisponible/invalide",
                                     entry=price, atr_pct=atr_pct, gap_pct=gap,
                                     setup_type=(structure or {}).get("setup_type"),
                                     structure_level=(structure or {}).get("structure_level"),
                                     invalidation_level=(structure or {}).get("invalidation_level"),
                                     regime=regime.get("regime"))
            if verbose:
                print("     ❌ SL structurel indisponible/invalide", flush=True)
            reject_stats["sl"] = reject_stats.get("sl", 0) + 1
            return None

        tp_ref_adj, trail_adj = adjust_risk_with_factors(
            tp_ref, spread_pct, vol_signal, cap_category, gap, held_pct
        )

        sl_final = validate_sl_bounds_only(structural_sl)
        if sl_final is None:
            _record_tp_sl_diagnostic(ticker, "stock", "SL_BOUNDS", "SL structurel hors bornes MAX",
                                     entry=price, sl_pct=structural_sl.get("sl_pct"),
                                     sl_price=structural_sl.get("sl_price"), sl_atr=structural_sl.get("sl_atr"),
                                     sl_min=INTRADAY_FILTERS.get("sl_min_pct"),
                                     sl_max=INTRADAY_FILTERS.get("sl_max_pct"), atr_pct=atr_pct,
                                     setup_type=(structure or {}).get("setup_type"),
                                     structure_level=(structure or {}).get("structure_level"),
                                     invalidation_level=(structure or {}).get("invalidation_level"),
                                     regime=regime.get("regime"))
            if verbose:
                print(
                    f"     ❌ SL structurel hors bornes MAX : {structural_sl['sl_pct']:.2f}% "
                    f"({structural_sl.get('sl_atr', 0):.2f} ATR)", flush=True
                )
            reject_stats["sl"] = reject_stats.get("sl", 0) + 1
            return None

        # Nouveau pré-contrôle d'admissibilité: le SL structurel reste strictement inchangé.
        analysis_now = datetime.now(MONTREAL_TZ)
        horizon_cap_pct, horizon_min = calculate_horizon_cap_pct(atr_pct, session, analysis_now, slot_min)
        min_rr = get_effective_min_rr(regime, slot_min)
        sl_max_horizon = (horizon_cap_pct / min_rr) if horizon_cap_pct is not None and min_rr > 0 else None
        if horizon_min <= 0:
            _record_tp_sl_diagnostic(ticker, "stock", "HORIZON_EXPIRED", "Horizon effectif <= 0; aucun TP réaliste",
                                     entry=price, sl_pct=sl_final, atr_pct=atr_pct,
                                     horizon_effective_min=horizon_min, min_rr_effectif=min_rr,
                                     sl_price=structural_sl.get("sl_price"), regime=regime.get("regime"), slot_min=slot_min)
            if verbose:
                print(f"     ❌ Horizon effectif {horizon_min:.1f} min <= 0: aucun TP réaliste.", flush=True)
            reject_stats["tp"] = reject_stats.get("tp", 0) + 1
            return None
        if sl_max_horizon is not None and structural_sl["sl_pct"] > sl_max_horizon + 1e-9:
            _record_tp_sl_diagnostic(ticker, "stock", "SL_HORIZON_MAX", "SL trop large pour l'horizon restant",
                                     entry=price, sl_pct=structural_sl["sl_pct"], sl_max_horizon_pct=sl_max_horizon,
                                     plafond_horizon_pct=horizon_cap_pct, horizon_effective_min=horizon_min,
                                     min_rr_effectif=min_rr, atr_pct=atr_pct, sl_price=structural_sl.get("sl_price"),
                                     regime=regime.get("regime"), slot_min=slot_min)
            if verbose:
                print(f"     ❌ SL {structural_sl['sl_pct']:.2f}% > SL max horizon {sl_max_horizon:.2f}% "
                      f"(plafond horizon {horizon_cap_pct:.2f}%, min R/R {min_rr:.1f}).", flush=True)
            reject_stats["sl"] = reject_stats.get("sl", 0) + 1
            return None

        if verbose and structural_sl.get("widened"):
            print(
                f"     📏 SL élargi au minimum (buffer → {structural_sl['sl_pct']:.2f}%)",
                flush=True
            )

        l2_result = calculate_synthetic_l2(
            ticker=ticker, direction=direction, current_price=price,
            spread_pct=spread_pct, vwap=vwap, poc=poc, verbose=False,
            hist=hist_1m
        )
        l2_score = l2_result["score"]
        l2_label = l2_result["label"]

        conv_label_prelim, _ = calculate_conviction(
            direction, gap, vol_signal, vwap, price, inst_score,
            regime.get("bias", "⚪ Neutral"), poc, l2_score,
            False, False, rs_data.get("rs20"), rs_data.get("rs5"), rs_data.get("rs_valid", False)
        )
        tp_ref_adj, tp_calib_trace = apply_tp_calibration(
            tp_ref_adj,
            direction=direction,
            regime_name=regime.get("regime", "Unknown"),
            conviction_label=conv_label_prelim,
            inst_interest=inst_score,
            atr_pct=atr_pct,
            verbose=verbose,
        )
        weak_max_rr = get_weak_setup_max_rr(conv_label_prelim, inst_score)
        if verbose and weak_max_rr is not None:
            print(f"     🔒 R/R plafonné à {weak_max_rr:.1f}:1 (setup faible)", flush=True)

        tp_candidates = _build_tp_candidates(
            entry=price, direction=direction,
            vwap=vwap, poc=poc,
            structure_hist=structure_hist,
            structure=structure,
            daily_ctx=daily_ctx,
        )
        tp_final, tp_source_label = compute_structural_tp(
            entry=price,
            sl_price=structural_sl["sl_price"],
            direction=direction,
            atr_tp_pct=tp_ref_adj,
            candidates=tp_candidates,
            min_rr=min_rr,
            lower_mult=INTRADAY_FILTERS.get("structural_tp_atr_lower_mult", 0.25),
            upper_mult=INTRADAY_FILTERS.get("structural_tp_atr_upper_mult", 1.20),
            max_rr=weak_max_rr,
            verbose=verbose,
            horizon_cap_pct=horizon_cap_pct,
            spread_pct=spread_pct,
        )
        if tp_final is None:
            tp_reject_reason, _tp_diag = _tp_rejection_reason(
                price, sl_final, min_rr, horizon_cap_pct, weak_max_rr, tp_candidates, spread_pct
            ) if horizon_cap_pct is not None else ("Aucun TP structurel valide (fallback ATR)",
                _tp_obstacle_diagnostic(price, tp_candidates, spread_pct, min_rr))
            _record_tp_sl_diagnostic(ticker, "stock", "TP_STRUCTURE", tp_reject_reason,
                                     entry=price, sl_pct=sl_final, sl_price=structural_sl.get("sl_price"),
                                     atr_pct=atr_pct, atr_tp_reference=tp_ref_adj,
                                     min_rr=min_rr, min_rr_effectif=min_rr, max_rr=weak_max_rr,
                                     plafond_horizon_pct=horizon_cap_pct, sl_max_horizon_pct=sl_max_horizon,
                                     horizon_effective_min=horizon_min, spread_pct=spread_pct,
                                     **_tp_diag,
                                     tp_candidates=tp_candidates,
                                     atr_lower_mult=INTRADAY_FILTERS.get("structural_tp_atr_lower_mult", 0.25),
                                     atr_upper_mult=INTRADAY_FILTERS.get("structural_tp_atr_upper_mult", 1.20),
                                     regime=regime.get("regime"), conviction=conv_label_prelim)
            if verbose:
                print("     ❌ Setup rejeté : aucun TP structurel valide", flush=True)
            reject_stats["tp"] = reject_stats.get("tp", 0) + 1
            return None

        if tp_final <= 0 or sl_final <= 0 or (tp_final / sl_final) < (min_rr - 1e-6):
            _record_tp_sl_diagnostic(ticker, "stock", "RR_MIN", "R/R final inférieur au minimum",
                                     entry=price, tp_pct=tp_final, sl_pct=sl_final,
                                     rr=(tp_final / sl_final if sl_final else None), min_rr=min_rr,
                                     tp_source=tp_source_label, atr_pct=atr_pct,
                                     plafond_horizon_pct=horizon_cap_pct, sl_max_horizon_pct=sl_max_horizon,
                                     horizon_effective_min=horizon_min, min_rr_effectif=min_rr,
                                     **_tp_obstacle_diagnostic(price, tp_candidates, spread_pct, min_rr),
                                     tp_candidates=tp_candidates, regime=regime.get("regime"))
            if verbose:
                print(
                    f"     ❌ R/R final {tp_final/sl_final:.2f}:1 < min {min_rr:.1f}:1",
                    flush=True
                )
            reject_stats["rr_min"] = reject_stats.get("rr_min", 0) + 1
            return None

        if conv_label_prelim == "Low" and inst_score <= 3:
            atr_hard_cap = (atr_pct * TP_CALIBRATION.get("atr_hard_cap_mult", 1.5)) if atr_pct else 6.0
            if tp_final > atr_hard_cap:
                _record_tp_sl_diagnostic(ticker, "stock", "TP_ATR_CAP", "TP supérieur au plafond ATR",
                                         entry=price, tp_pct=tp_final, sl_pct=sl_final,
                                         atr_pct=atr_pct, atr_hard_cap=atr_hard_cap,
                                         conviction=conv_label_prelim, inst_interest=inst_score,
                                         min_rr_effectif=min_rr, plafond_horizon_pct=horizon_cap_pct,
                                         sl_max_horizon_pct=sl_max_horizon, horizon_effective_min=horizon_min,
                                         tp_source=tp_source_label, regime=regime.get("regime"))
                if verbose:
                    print(
                        f"     🚨 GARDE-FOU COHÉRENCE: TP {tp_final:.2f}% > cap ATR "
                        f"{atr_hard_cap:.2f}% (conv Low, inst {inst_score}) → rejet",
                        flush=True
                    )
                reject_stats["atr_cap"] = reject_stats.get("atr_cap", 0) + 1
                return None

        tp_mult = 1 + tp_final / 100
        sl_mult = 1 - sl_final / 100
        trail_base = 2.5 if score >= 8 else 3.0 if score >= 6 else 4.0
        trail = compute_coherent_trailing(trail_base, trail_adj, sl_final)

        if verbose:
            print(
                f"     🎯 TP structurel : {tp_final:.2f}% [{tp_source_label}] "
                f"| SL : {sl_final:.2f}% | R/R : {tp_final/sl_final:.2f}:1",
                flush=True
            )

        return {
            "ticker": ticker, "exchange": exchange, "price": price, "gap": gap,
            "rs20": rs_data.get("rs20"), "rs5": rs_data.get("rs5"),
            "rs_date": rs_data.get("rs_date"), "rs_valid": rs_data.get("rs_valid", False),
            "is_inverse_etf": False, "is_inverse_1x": False,
            "score": score, "vol_ratio": vol_signal, "vol_ratio_raw": vol_ratio, "cap_category": cap_category,
            "confidence": confidence, "spread_pct": spread_pct, "direction": direction,
            "tp_mult": round(tp_mult, 3), "sl_mult": round(sl_mult, 3),
            "trail_pct": round(trail, 2), "tp_pct": round(tp_final, 2),
            "sl_pct": round(sl_final, 2), "inst_interest": inst_score,
            "short_ratio": short_ratio, "vwap": vwap, "poc": poc,
            "synthetic_l2_score": l2_score, "synthetic_l2_label": l2_label,
            "atr_pct": round(atr_pct, 2) if atr_pct is not None else None,
            "rvol_intraday": round(rvol, 2) if rvol is not None else None,
            "min_rr_regime": min_rr,
            "min_rr_effectif": min_rr,
            "plafond_horizon_pct": round(horizon_cap_pct, 3) if horizon_cap_pct is not None else None,
            "sl_max_horizon_pct": round(sl_max_horizon, 3) if sl_max_horizon is not None else None,
            "horizon_effective_min": round(horizon_min, 1),
            "tp_source": tp_source_label,
            "setup_type": (structure or {}).get("setup_type", "N/A"),
            "structure_level": (structure or {}).get("structure_level"),
            "invalidation_level": (structure or {}).get("invalidation_level"),
            "sl_atr": round(structural_sl.get("sl_atr"), 2) if structural_sl else None,
            "sl_widened": structural_sl.get("widened", False),
            "tp_calibration": tp_calib_trace,
            "conviction_prelim": conv_label_prelim,
            "weak_setup_max_rr": weak_max_rr,
            "held_missing": held_missing,
            "quote_age_min": round(quote_age, 1) if quote_age is not None else None,
        }
    except Exception as e:
        if verbose:
            print(f"  ⚠️ Ticker indisponible: {type(e).__name__}: {e}", flush=True)
        reject_stats["exception"] = reject_stats.get("exception", 0) + 1
        return None
    finally:
        _log_score_threshold_dossier(ticker, "stock", SCORE_MIN_STOCKS, locals())

def analyze_etf(ticker, regime=None, reject_stats=None, session="morning", slot_min=None):
    if reject_stats is None:
        reject_stats = {}
    if regime is None:
        regime = _default_regime()
    try:
        stock = yf.Ticker(ticker, session=HTTP_SESSION)
        info = stock.info
        hist = stock.history(period="1mo")
        time.sleep(random.uniform(0.3, 0.6))
        price = info.get("regularMarketPrice") or info.get("currentPrice")
        if not price:
            if not hist.empty and len(hist) > 0:
                price = hist["Close"].iloc[-1]
            else:
                reject_stats["data_missing"] = reject_stats.get("data_missing", 0) + 1
                return None
        if price < PRICE_MIN_ETFS or price > PRICE_MAX_ETFS:
            reject_stats["price_limits"] = reject_stats.get("price_limits", 0) + 1
            return None
        quote_age = _quote_age_minutes(info)
        is_inverse_etf = ticker in INVERSE_ETF_SET
        is_inverse_1x = ticker in INVERSE_ETF_1X_SET
        bid = info.get("bid")
        ask = info.get("ask")
        spread_pct = 0.0
        if bid and ask and bid > 0 and ask > 0:
            mid = (bid + ask) / 2
            spread_pct = ((ask - bid) / mid) * 100
            spread_limit = CONFIG["max_spread_pct_inverse_etf"] if is_inverse_etf else MAX_SPREAD_PCT
            if spread_pct > spread_limit:
                reject_stats["spread"] = reject_stats.get("spread", 0) + 1
                return None
        if hist.empty or len(hist) < 2:
            reject_stats["data_missing"] = reject_stats.get("data_missing", 0) + 1
            return None
        closes = hist["Close"]
        volumes = hist["Volume"]
        prev_close = closes.iloc[-2]
        if not prev_close:
            reject_stats["data_missing"] = reject_stats.get("data_missing", 0) + 1
            return None
        gap = ((price - prev_close) / prev_close) * 100
        volume = info.get("volume", 0)
        avg_vol = volumes.mean() if len(volumes) > 0 else volume
        vol_ratio = volume / avg_vol if avg_vol > 0 else 1
        aum = info.get("totalAssets", 0) or info.get("assetsUnderManagement", 0)

        bias_clean = _clean_bias(regime.get("bias", "Neutral"))
        if is_inverse_etf:
            gap_min_long = 0.35 if is_inverse_1x else 0.50
        else:
            gap_min_long = 0.5 + regime.get("gap_min_long_adj", 0.0)
        score = 0
        if gap_min_long <= gap <= 8:
            direction = "LONG"
            score += 1
        else:
            reject_stats["gap"] = reject_stats.get("gap", 0) + 1
            return None


        etf_vol_deferred = bool(ROBUST_CONFIG.get("rvol_for_volume_signals", False))
        if not etf_vol_deferred and vol_ratio > 0.3:
            score += 1
        if aum > 50_000_000 or aum == 0:
            score += 1
        if len(closes) > 14:
            rsi = calculate_rsi(closes)
            if rsi and 35 <= rsi <= 80:
                score += 1
        if len(closes) >= 20:
            sma20 = closes.rolling(20).mean().iloc[-1]
            if sma20:
                if price > 0.7 * sma20:
                    score += 1

        # v4.4 — P2 : filtre de score AVANT le téléchargement de structure 5 min
        timing_pen = get_timing_penalty()
        effective_score_min = min(5, SCORE_MIN_ETFS + regime.get("score_min_etf_adj", 0) + timing_pen)
        if score + (1 if etf_vol_deferred else 0) < effective_score_min:
            reject_stats["score"] = reject_stats.get("score", 0) + 1
            return None

        structure_hist = fetch_intraday_structure(ticker)
        rvol = calculate_intraday_rvol_from_hist(structure_hist) \
               if INTRADAY_FILTERS.get("rvol_enabled", True) else None

        if rvol is not None and rvol <= 0.01:
            rvol = None

        now_min = datetime.now(MONTREAL_TZ).hour * 60 + datetime.now(MONTREAL_TZ).minute
        if rvol is not None and now_min >= INTRADAY_FILTERS.get("rvol_apply_reject_after_min", 660):
            if rvol < INTRADAY_FILTERS.get("rvol_reject_below", 0.5):
                print(f"  ❌ ETF {ticker}: RVOL intraday x{rvol:.2f} trop faible", flush=True)
                reject_stats["rvol"] = reject_stats.get("rvol", 0) + 1
                return None

        vol_signal = vol_ratio
        if etf_vol_deferred:
            if rvol is not None and rvol >= INTRADAY_FILTERS.get("rvol_weak_threshold", 0.8):
                score += 1
            vol_signal = rvol if rvol is not None else vol_ratio
            if score < effective_score_min:
                reject_stats["score"] = reject_stats.get("score", 0) + 1
                return None

        exchange = get_exchange(info)
        confidence = get_confidence_score(score, vol_signal, gap, "Large Cap")
        inst_score, inst_details = calculate_institutional_interest(info, price, vol_signal, gap, direction)
        hist_1m = fetch_intraday_1m(ticker)
        vwap, poc = compute_vwap_poc(hist_1m)
        if vwap is None or poc is None:
            reject_stats["vwap_na"] = reject_stats.get("vwap_na", 0) + 1
            vwap, poc = None, None
        short_ratio = info.get("shortRatio", None)

        prior_high, prior_low = _prior_day_hl_from_daily(hist)
        daily_ctx = {"atr_pct": None, "prior_high": prior_high, "prior_low": prior_low}

        if len(hist) >= 15:
            daily_ctx["atr_pct"] = calculate_atr_pct_from_ohlc(
                hist["High"].astype(float), hist["Low"].astype(float), hist["Close"].astype(float), 14
            )
        atr_pct = daily_ctx["atr_pct"]

        tp_ref = estimate_tp_pct_from_atr(atr_pct, gap, score, regime.get("tp_mult_adj", 1.0))
        if tp_ref is None:
            if abs(gap) >= 6:
                tp_ref = 1.5 + (score - 3) * 0.5
            elif abs(gap) >= 3:
                tp_ref = 1.0 + (score - 3) * 0.5
            else:
                tp_ref = 0.5 + (score - 3) * 0.5
            tp_ref *= regime.get("tp_mult_adj", 1.0)

        structure = detect_setup_structure(structure_hist, price, direction, gap, vwap, poc)
        structural_sl = calculate_structural_sl(
            price, direction, structure, regime_sl_mult=regime.get("sl_mult_adj", 1.0)
        )
        if structural_sl is None:
            _record_tp_sl_diagnostic(ticker, "etf", "SL_STRUCTURE", "SL structurel indisponible/invalide",
                                     entry=price, atr_pct=atr_pct, gap_pct=gap,
                                     setup_type=(structure or {}).get("setup_type"),
                                     structure_level=(structure or {}).get("structure_level"),
                                     invalidation_level=(structure or {}).get("invalidation_level"),
                                     regime=regime.get("regime"))
            print(f"  ❌ ETF {ticker}: SL structurel indisponible/invalide", flush=True)
            reject_stats["sl"] = reject_stats.get("sl", 0) + 1
            return None

        held_missing = inst_details.get("held_missing", False)
        held_pct = 0.5 if held_missing else inst_details.get("held", 0.5)
        tp_ref_adj, trail_adj = adjust_risk_with_factors(
            tp_ref, spread_pct, vol_signal, "Large Cap", gap, held_pct
        )

        sl_final = validate_sl_bounds_only(structural_sl)
        if sl_final is None:
            _record_tp_sl_diagnostic(ticker, "etf", "SL_BOUNDS", "SL structurel hors bornes MAX",
                                     entry=price, sl_pct=structural_sl.get("sl_pct"),
                                     sl_price=structural_sl.get("sl_price"), sl_atr=structural_sl.get("sl_atr"),
                                     atr_pct=atr_pct, regime=regime.get("regime"))
            print(
                f"  ❌ ETF {ticker}: SL structurel hors bornes MAX "
                f"{structural_sl['sl_pct']:.2f}% ({structural_sl.get('sl_atr', 0):.2f} ATR)", flush=True
            )
            reject_stats["sl"] = reject_stats.get("sl", 0) + 1
            return None

        # Nouveau pré-contrôle d'admissibilité: aucun déplacement du SL structurel.
        analysis_now = datetime.now(MONTREAL_TZ)
        horizon_cap_pct, horizon_min = calculate_horizon_cap_pct(atr_pct, session, analysis_now, slot_min)
        min_rr = get_effective_min_rr(regime, slot_min)
        sl_max_horizon = (horizon_cap_pct / min_rr) if horizon_cap_pct is not None and min_rr > 0 else None
        if horizon_min <= 0:
            _record_tp_sl_diagnostic(ticker, "etf", "HORIZON_EXPIRED", "Horizon effectif <= 0; aucun TP réaliste",
                                     entry=price, sl_pct=sl_final, atr_pct=atr_pct,
                                     horizon_effective_min=horizon_min, min_rr_effectif=min_rr,
                                     sl_price=structural_sl.get("sl_price"), regime=regime.get("regime"), slot_min=slot_min)
            print(f"  ❌ ETF {ticker}: horizon effectif {horizon_min:.1f} min <= 0; aucun TP réaliste.", flush=True)
            reject_stats["tp"] = reject_stats.get("tp", 0) + 1
            return None
        if sl_max_horizon is not None and structural_sl["sl_pct"] > sl_max_horizon + 1e-9:
            _record_tp_sl_diagnostic(ticker, "etf", "SL_HORIZON_MAX", "SL trop large pour l'horizon restant",
                                     entry=price, sl_pct=structural_sl["sl_pct"], sl_max_horizon_pct=sl_max_horizon,
                                     plafond_horizon_pct=horizon_cap_pct, horizon_effective_min=horizon_min,
                                     min_rr_effectif=min_rr, atr_pct=atr_pct, sl_price=structural_sl.get("sl_price"),
                                     regime=regime.get("regime"), slot_min=slot_min)
            print(f"  ❌ ETF {ticker}: SL {structural_sl['sl_pct']:.2f}% > SL max horizon {sl_max_horizon:.2f}% "
                  f"(plafond horizon {horizon_cap_pct:.2f}%, min R/R {min_rr:.1f}).", flush=True)
            reject_stats["sl"] = reject_stats.get("sl", 0) + 1
            return None

        l2_result = calculate_synthetic_l2(
            ticker=ticker, direction=direction, current_price=price,
            spread_pct=spread_pct, vwap=vwap, poc=poc, verbose=False,
            hist=hist_1m
        )
        l2_score = l2_result["score"]
        l2_label = l2_result["label"]

        conv_label_prelim, _ = calculate_conviction(
            direction, gap, vol_signal, vwap, price, inst_score,
            regime.get("bias", "⚪ Neutral"), poc, l2_score,
            is_inverse_etf, is_inverse_1x, None, None, False
        )
        tp_ref_adj, tp_calib_trace = apply_tp_calibration(
            tp_ref_adj,
            direction=direction,
            regime_name=regime.get("regime", "Unknown"),
            conviction_label=conv_label_prelim,
            inst_interest=inst_score,
            atr_pct=atr_pct,
            verbose=False,
        )
        weak_max_rr = get_weak_setup_max_rr(conv_label_prelim, inst_score)

        tp_candidates = _build_tp_candidates(
            entry=price, direction=direction,
            vwap=vwap, poc=poc,
            structure_hist=structure_hist,
            structure=structure,
            daily_ctx=daily_ctx,
        )
        tp_final, tp_source_label = compute_structural_tp(
            entry=price,
            sl_price=structural_sl["sl_price"],
            direction=direction,
            atr_tp_pct=tp_ref_adj,
            candidates=tp_candidates,
            min_rr=min_rr,
            lower_mult=INTRADAY_FILTERS.get("structural_tp_atr_lower_mult", 0.25),
            upper_mult=INTRADAY_FILTERS.get("structural_tp_atr_upper_mult", 1.20),
            max_rr=weak_max_rr,
            verbose=False,
            horizon_cap_pct=horizon_cap_pct,
            spread_pct=spread_pct,
        )
        if tp_final is None:
            tp_reject_reason, _tp_diag = _tp_rejection_reason(
                price, sl_final, min_rr, horizon_cap_pct, weak_max_rr, tp_candidates, spread_pct
            ) if horizon_cap_pct is not None else ("Aucun TP structurel valide (fallback ATR)",
                _tp_obstacle_diagnostic(price, tp_candidates, spread_pct, min_rr))
            _record_tp_sl_diagnostic(ticker, "etf", "TP_STRUCTURE", tp_reject_reason,
                                     entry=price, sl_pct=sl_final, sl_price=structural_sl.get("sl_price"),
                                     atr_pct=atr_pct, atr_tp_reference=tp_ref_adj,
                                     min_rr=min_rr, min_rr_effectif=min_rr, max_rr=weak_max_rr,
                                     plafond_horizon_pct=horizon_cap_pct, sl_max_horizon_pct=sl_max_horizon,
                                     horizon_effective_min=horizon_min, spread_pct=spread_pct,
                                     **_tp_diag,
                                     tp_candidates=tp_candidates,
                                     atr_lower_mult=INTRADAY_FILTERS.get("structural_tp_atr_lower_mult", 0.25),
                                     atr_upper_mult=INTRADAY_FILTERS.get("structural_tp_atr_upper_mult", 1.20),
                                     regime=regime.get("regime"), conviction=conv_label_prelim)
            print(f"  ❌ ETF {ticker}: aucun TP structurel valide (fenêtre ATR / R/R / structure)", flush=True)
            reject_stats["tp"] = reject_stats.get("tp", 0) + 1
            return None

        if tp_final <= 0 or sl_final <= 0 or (tp_final / sl_final) < (min_rr - 1e-6):
            _record_tp_sl_diagnostic(ticker, "etf", "RR_MIN", "R/R final inférieur au minimum",
                                     entry=price, tp_pct=tp_final, sl_pct=sl_final,
                                     rr=(tp_final / sl_final if sl_final else None), min_rr=min_rr,
                                     tp_source=tp_source_label, atr_pct=atr_pct,
                                     plafond_horizon_pct=horizon_cap_pct, sl_max_horizon_pct=sl_max_horizon,
                                     horizon_effective_min=horizon_min, min_rr_effectif=min_rr,
                                     **_tp_obstacle_diagnostic(price, tp_candidates, spread_pct, min_rr),
                                     tp_candidates=tp_candidates, regime=regime.get("regime"))
            print(
                f"  ❌ ETF {ticker}: R/R final {tp_final/sl_final:.2f}:1 < min {min_rr:.1f}:1",
                flush=True
            )
            reject_stats["rr_min"] = reject_stats.get("rr_min", 0) + 1
            return None

        if conv_label_prelim == "Low" and inst_score <= 3:
            atr_hard_cap = (atr_pct * TP_CALIBRATION.get("atr_hard_cap_mult", 1.5)) if atr_pct else 6.0
            if tp_final > atr_hard_cap:
                _record_tp_sl_diagnostic(ticker, "etf", "TP_ATR_CAP", "TP supérieur au plafond ATR",
                                         entry=price, tp_pct=tp_final, sl_pct=sl_final,
                                         atr_pct=atr_pct, atr_hard_cap=atr_hard_cap,
                                         conviction=conv_label_prelim, inst_interest=inst_score,
                                         min_rr_effectif=min_rr, plafond_horizon_pct=horizon_cap_pct,
                                         sl_max_horizon_pct=sl_max_horizon, horizon_effective_min=horizon_min,
                                         tp_source=tp_source_label, regime=regime.get("regime"))
                print(
                    f"  ❌ ETF {ticker}: garde-fou cohérence TP {tp_final:.2f}% > cap ATR "
                    f"{atr_hard_cap:.2f}% (conv Low, inst {inst_score})", flush=True
                )
                reject_stats["atr_cap"] = reject_stats.get("atr_cap", 0) + 1
                return None

        tp_mult = 1 + tp_final / 100
        sl_mult = 1 - sl_final / 100
        trail = compute_coherent_trailing(3.0, trail_adj, sl_final)

        return {
            "ticker": ticker, "exchange": exchange, "price": price, "gap": gap,
            "is_inverse_etf": is_inverse_etf, "is_inverse_1x": is_inverse_1x,
            "rs20": None, "rs5": None, "rs_date": None, "rs_valid": False,
            "score": score, "vol_ratio": vol_signal, "vol_ratio_raw": vol_ratio,
            "aum_m": round(aum / 1_000_000, 1) if aum else 0,
            "confidence": confidence, "spread_pct": spread_pct, "direction": direction,
            "tp_mult": round(tp_mult, 3), "sl_mult": round(sl_mult, 3),
            "trail_pct": round(trail, 2), "tp_pct": round(tp_final, 2),
            "sl_pct": round(sl_final, 2), "inst_interest": inst_score,
            "atr_pct": round(atr_pct, 2) if atr_pct is not None else None,
            "rvol_intraday": round(rvol, 2) if rvol is not None else None,
            "min_rr_regime": min_rr,
            "min_rr_effectif": min_rr,
            "plafond_horizon_pct": round(horizon_cap_pct, 3) if horizon_cap_pct is not None else None,
            "sl_max_horizon_pct": round(sl_max_horizon, 3) if sl_max_horizon is not None else None,
            "horizon_effective_min": round(horizon_min, 1),
            "tp_source": tp_source_label,
            "short_ratio": short_ratio, "vwap": vwap, "poc": poc,
            "synthetic_l2_score": l2_score, "synthetic_l2_label": l2_label,
            "setup_type": (structure or {}).get("setup_type", "N/A"),
            "structure_level": (structure or {}).get("structure_level"),
            "invalidation_level": (structure or {}).get("invalidation_level"),
            "sl_atr": round(structural_sl.get("sl_atr"), 2) if structural_sl else None,
            "sl_widened": structural_sl.get("widened", False),
            "tp_calibration": tp_calib_trace,
            "conviction_prelim": conv_label_prelim,
            "weak_setup_max_rr": weak_max_rr,
            "held_missing": held_missing,
            "quote_age_min": round(quote_age, 1) if quote_age is not None else None,
        }
    except Exception as e:
        print(f"  ⚠️ ETF indisponible ({ticker}): {type(e).__name__}: {e}", flush=True)
        reject_stats["exception"] = reject_stats.get("exception", 0) + 1
        return None
    finally:
        _log_score_threshold_dossier(ticker, "etf", SCORE_MIN_ETFS, locals())

def calculate_quantity(entry, stop, capital, risk_pct, max_cap_pct):
    risk_amount = capital * risk_pct
    max_exposure = capital * max_cap_pct
    stop_dist = abs(entry - stop)
    if stop_dist <= 0:
        return 0
    qty_risk = int(risk_amount / stop_dist)
    qty_cap = int(max_exposure / entry)
    return max(0, min(qty_risk, qty_cap))

def format_price(p):
    return f"{p:.2f}"

def compute_position_size_pct(verdict, conviction, rank="1/1"):
    """v4.6 — palier de taille (% de la quantité maximale autorisée).
    Le VERDICT fixe le palier ; une CONVICTION Low retire un cran ; un RANK 2/2
    est plafonné. Indépendant du régime, du biais de marché et de la direction."""
    cfg = SIZING_CONFIG
    if not cfg.get("enabled", True):
        return 100.0, "sizing désactivé"
    tiers = [float(x) for x in cfg.get("tiers_pct", [33, 67, 100])]
    idx = {"Mixed": 0, "Favorable": 1, "Strong": 2}.get(verdict, 0)
    reason = verdict
    if conviction == "Low":
        idx = max(0, idx - int(cfg.get("low_conviction_notches", 1)))
        reason += " + Low conviction"
    pct = tiers[min(idx, len(tiers) - 1)]
    try:
        rank_pos = int(str(rank).split("/")[0])
    except Exception:
        rank_pos = 1
    cap = float(cfg.get("rank2_cap_pct", 67))
    if rank_pos >= 2 and pct > cap:
        pct = cap
        reason += f" + rank {rank}"
    return pct, reason

def _grade(data, bias):
    """VERDICT et CONVICTION d'un candidat (mêmes calculs que le message Telegram)."""
    verdict = get_verdict(data["confidence"])[0]
    conv, _ = calculate_conviction(
        data["direction"], data["gap"], data["vol_ratio"], data.get("vwap"), data["price"],
        data["inst_interest"], bias, data.get("poc"), data.get("synthetic_l2_score", 50),
        data.get("is_inverse_etf", False), data.get("is_inverse_1x", False),
        data.get("rs20"), data.get("rs5"), data.get("rs_valid", False)
    )
    return verdict, conv

def build_setup_message(data, is_etf=False, bias="⚪ Neutral", rank="1/1", regime=None):
    if regime is None:
        regime = _default_regime()

    entry = data["price"]
    direction = data["direction"]
    tp_pct = data.get("tp_pct", 0.0)
    sl_pct = data.get("sl_pct", 0.0)
    trail_pct = data.get("trail_pct", 0.0)
    tp_source = data.get("tp_source", None)

    tp = round(entry * (1 + tp_pct / 100), 2)
    sl = round(entry * (1 - sl_pct / 100), 2)
    gain_display = f"+{tp_pct:.1f}%"
    loss_display = f"-{sl_pct:.1f}%"

    base_qty = calculate_quantity(entry, sl, CAPITAL, RISK_PER_TRADE, MAX_CAPITAL_PER_POSITION)
    unit_label = "shares" if not is_etf else "units"

    trail_price = round(entry * (1 - trail_pct / 100), 2)

    spread_display = ""
    if data.get("spread_pct", 0) > 0:
        spread_usd = round((data["spread_pct"] / 100) * entry, 2)
        spread_display = f" | Spread: {data['spread_pct']:.2f}% (${spread_usd:.2f})"

    gap_display = f"{data.get('gap', 0.0):+.2f}%"

    verdict_text, verdict_emoji = get_verdict(data["confidence"])
    direction_emoji = "📈 LONG"

    inst = data.get("inst_interest", 0)
    inst_label = "High" if inst >= 7 else "Moderate" if inst >= 4 else "Low"

    conv_label, conv_emoji = calculate_conviction(
        direction,
        data["gap"],
        data["vol_ratio"],
        data.get("vwap"),
        entry,
        inst,
        bias,
        data.get("poc"),
        data.get("synthetic_l2_score", 50),
        data.get("is_inverse_etf", False), data.get("is_inverse_1x", False),
        data.get("rs20"), data.get("rs5"), data.get("rs_valid", False),
    )

    # v4.6 — Q1/Q2 : quantité = palier x quantité maximale autorisée
    size_pct, size_reason = compute_position_size_pct(verdict_text, conv_label, rank)
    qty = int(base_qty * size_pct / 100.0)
    if base_qty > 0:
        qty = max(1, qty)

    regime_name = regime.get("regime", "Unknown")
    volatility = regime.get("volatility", "Normal")
    adx = regime.get("adx")
    adx_display = f"{adx:.1f}" if isinstance(adx, (int, float)) else "N/A"

    is_inverse_etf = bool(data.get("is_inverse_etf", False))
    heading = ("🛡️ BEST INVERSE ETF SETUP (RISK-OFF)" if is_inverse_etf
               else "🚀 BEST ETF SETUP" if is_etf else "🚀 BEST STOCK SETUP")

    rr_tp = tp_pct / sl_pct if sl_pct > 0 else 0.0
    min_rr = data.get("min_rr_regime", get_min_rr_for_regime(regime))

    if tp_source:
        abbr = _TP_SOURCE_ABBR.get(tp_source, tp_source)
        tp_tag = f" [{abbr}]"
    else:
        tp_tag = ""

    msg = f"{heading}\n"
    msg += f"🔹 {data['ticker']} ({data['exchange']}){spread_display} | GAP: {gap_display}\n"
    msg += f"  Direction: {direction_emoji}\n"
    msg += f"  🧭 Regime: {regime_name} | Vol: {volatility} | ADX: {adx_display}\n"
    msg += f"  Market Bias: {bias}\n"
    msg += f"  🏛️ Institutional Interest: {inst}/10 ({inst_label})\n"
    msg += f"  ⚖️ VERDICT: {verdict_emoji} {verdict_text} | CONVICTION: {conv_emoji} {conv_label} | RANK: {rank}\n"
    msg += f"  🎯 ENTRY: ${format_price(entry)}\n"
    msg += f"  📦 QUANTITY: {qty} {unit_label}\n"
    msg += f"  🏁 TP: ${format_price(tp)} ({gain_display}){tp_tag}\n"
    msg += f"  🛑 STOP LOSS: ${format_price(sl)} ({loss_display})\n"
    msg += f"  🔄 TRAILING STOP: ${format_price(trail_price)} → {trail_pct:.1f}%\n"
    risk_1r = abs(entry - sl)
    trigger_1r = round(entry + risk_1r, 2)
    msg += f"  🛡️ BREAKEVEN (+1R): ${format_price(trigger_1r)} → déplacer manuellement le SL à ${format_price(entry)}\n"
    flat_h, flat_m = get_intraday_flat_cutoff()
    msg += f"  📊 R/R → {rr_tp:.1f}:1 | Min. régime: {min_rr:.1f}:1\n"

    return msg

def wait_until_target(target_hour, target_minute):
    target = datetime.now(MONTREAL_TZ).replace(
        hour=target_hour, minute=target_minute, second=0, microsecond=0
    )
    if target <= datetime.now(MONTREAL_TZ):
        target += timedelta(minutes=SCAN_INTERVAL)

    diff_init = (target - datetime.now(MONTREAL_TZ)).total_seconds()
    print(f"⏳ Attente jusqu'à {target.strftime('%H:%M')}... ({diff_init/60:.1f} min)", flush=True)

    last_heartbeat = datetime.now(MONTREAL_TZ)

    while True:
        now = datetime.now(MONTREAL_TZ)
        if now >= target:
            break
        time.sleep(30)
        now = datetime.now(MONTREAL_TZ)
        if now >= target:
            break
        if (now - last_heartbeat).total_seconds() >= 300:
            remaining = (target - now).total_seconds()
            print(f"💤 ... encore {remaining/60:.1f} min avant {target.strftime('%H:%M')}", flush=True)
            last_heartbeat = now

def _reset_reject_stats():
    return {
        "price_limits": 0, "spread": 0, "gap": 0, "vol_ratio": 0,
        "rvol": 0, "score": 0, "sl": 0, "tp": 0, "rr_min": 0,
        "atr_cap": 0, "direction": 0, "exception": 0, "data_missing": 0,
        "vwap_na": 0, "na_float": 0, "na_beta": 0, "na_short_ratio": 0,
    }

def _print_reject_stats(stats, label):
    info_keys = {"vwap_na", "na_float", "na_beta", "na_short_ratio"}
    rej = {k: v for k, v in stats.items() if v > 0 and k not in info_keys}
    gaps = {k: v for k, v in stats.items() if v > 0 and k in info_keys}
    if rej:
        detail = " ".join(f"{k}={v}" for k, v in rej.items())
        print(f"  📊 Rejets {label}: {detail}", flush=True)
    if gaps:
        detail = " ".join(f"{k}={v}" for k, v in gaps.items())
        print(f"  📉 Données manquantes {label} (non-rejets): {detail}", flush=True)

def _select_top_candidates_with_diversity_rules(stocks_results, etfs_results, market_bias):
    """Sélection LONG-only : meilleur stock et meilleur ETF, si disponibles.

    Le classement de priorité existant est conservé. Comme tous les candidats
    """
    selected = []
    for candidates, is_etf, label in ((stocks_results, False, "stock"), (etfs_results, True, "ETF")):
        # Garde-fou final : seul un candidat LONG peut entrer dans la sélection.
        candidates = [c for c in candidates if c.get("direction") == "LONG"]
        if not candidates:
            continue
        ranked = [(calculate_priority_score(c, market_bias, is_etf), c) for c in candidates]
        ranked.sort(key=lambda item: item[0], reverse=True)
        priority, best = ranked[0]
        print(f"     🎯 Meilleur {label} LONG retenu : {best['ticker']} ({priority:.1f})", flush=True)
        selected.append((best, is_etf))
    if not selected:
        print("     ℹ️ Aucun candidat LONG admissible.", flush=True)
    return selected


TELEGRAM_ELIGIBILITY = {
    "enabled": True,
    "verdicts": ("Strong", "Favorable"),
    "convictions": ("High", "Moderate"),
    "low_min_green": 3,
}


def _telegram_green_count(cand):
    """Compte les 5 critères verts avec les seuils propres aux ETF inversés."""
    return _green_count_for_conviction(
        cand["direction"], cand["gap"], cand["vol_ratio"], cand.get("vwap"),
        cand["price"], cand["inst_interest"], cand.get("poc"),
        cand.get("synthetic_l2_score", 50), cand.get("is_inverse_etf", False),
        cand.get("is_inverse_1x", False),
    )


def _filter_telegram_eligible(stocks_results, etfs_results, market_bias):
    """Sépare les candidats Telegram normaux des Favorable/Low de repli.

    Normaux : Strong/Favorable High ou Moderate, et Strong/Low avec >=3/5 verts.
    Repli : Favorable/Low avec >=3/5 verts, utilisable seulement si aucun
    Strong/Favorable High ou Moderate n'est finalement sélectionné.
    Mixed et les Low avec moins de 3/5 verts sont toujours exclus.
    """
    if not TELEGRAM_ELIGIBILITY.get("enabled", True):
        return stocks_results, etfs_results, [], []

    ok_v = TELEGRAM_ELIGIBILITY["verdicts"]
    ok_c = TELEGRAM_ELIGIBILITY["convictions"]
    low_min = int(TELEGRAM_ELIGIBILITY.get("low_min_green", 3))

    def _split(cands, label):
        primary, fallback, dropped = [], [], []
        for cand in cands:
            verdict, conviction = _grade(cand, market_bias)
            green_count = _telegram_green_count(cand) if conviction == "Low" else None

            if verdict not in ok_v:
                dropped.append(f"{cand['ticker']} ({verdict}/{conviction})")
            elif conviction in ok_c:
                primary.append(cand)
            elif conviction == "Low" and green_count >= low_min:
                if verdict == "Strong":
                    primary.append(cand)
                    print(
                        f"  ✅ {label} Strong/Low pleinement admissible : "
                        f"{cand['ticker']} ({green_count}/5 verts)",
                        flush=True
                    )
                elif verdict == "Favorable":
                    fallback.append(cand)
                    print(
                        f"  🟡 {label} Favorable/Low placé en repli : "
                        f"{cand['ticker']} ({green_count}/5 verts)",
                        flush=True
                    )
            else:
                detail = f", {green_count}/5 verts" if conviction == "Low" else ""
                dropped.append(f"{cand['ticker']} ({verdict}/{conviction}{detail})")

        if dropped:
            print(
                f"  🚫 {label} non éligibles Telegram (Verdict/Conviction) : "
                + ", ".join(dropped),
                flush=True
            )
        return primary, fallback

    stocks_primary, stocks_fallback = _split(stocks_results, "STOCKS")
    etfs_primary, etfs_fallback = _split(etfs_results, "ETFS")

    print(
        f"✅ Éligibles Telegram prioritaires : "
        f"{len(stocks_primary)}/{len(stocks_results)} stocks, "
        f"{len(etfs_primary)}/{len(etfs_results)} ETFs (dont inversés) | "
        f"Favorable/Low en repli : {len(stocks_fallback)} stocks, "
        f"{len(etfs_fallback)} ETFs",
        flush=True
    )
    return stocks_primary, etfs_primary, stocks_fallback, etfs_fallback


def _telegram_non_admission_reason(candidate, market_bias):
    """Retourne le motif réel d'exclusion Telegram/sélection, sans changer les règles."""
    if not TELEGRAM_ELIGIBILITY.get("enabled", True):
        if candidate.get("direction") != "LONG":
            return f"Direction {candidate.get('direction', 'N/A')} non admise : stratégie LONG only."
        return None

    verdict, conviction = _grade(candidate, market_bias)
    allowed_verdicts = TELEGRAM_ELIGIBILITY["verdicts"]
    allowed_convictions = TELEGRAM_ELIGIBILITY["convictions"]
    low_min = int(TELEGRAM_ELIGIBILITY.get("low_min_green", 3))

    # Même ordre de priorité que _filter_telegram_eligible().
    if verdict not in allowed_verdicts:
        return (
            f"Verdict {verdict} non admissible pour Telegram "
            f"(verdicts autorisés : {'/'.join(allowed_verdicts)})."
        )

    if conviction in allowed_convictions:
        # Le candidat est admissible Telegram; le filtre de sélection LONG-only
        # est contrôlé ensuite, si nécessaire.
        if candidate.get("direction") != "LONG":
            return f"Direction {candidate.get('direction', 'N/A')} non admise : stratégie LONG only."
        return None

    if conviction == "Low":
        green_count = _telegram_green_count(candidate)
        if green_count < low_min:
            return (
                f"Conviction Low : {green_count}/5 critères verts "
                f"(minimum requis : {low_min}/5)."
            )

        # Strong/Low >= seuil est primaire; Favorable/Low >= seuil est un
        # candidat de repli. Tous deux sont admissibles selon les règles E2/E3.
        if verdict in ("Strong", "Favorable"):
            if candidate.get("direction") != "LONG":
                return f"Direction {candidate.get('direction', 'N/A')} non admise : stratégie LONG only."
            return None

    return (
        f"Combinaison Verdict/Conviction {verdict}/{conviction} "
        "non couverte par les règles d'admissibilité Telegram."
    )


def _best_non_admitted_candidate(candidates, is_etf, market_bias):
    """Meilleur candidat non admis (Telegram ou rejet technique SL/TP/RR)."""
    rejected = []
    for candidate in candidates:
        telegram_reason = _telegram_non_admission_reason(candidate, market_bias)
        technical_reason = candidate.get("watch_rejection_reason")
        reason = technical_reason or telegram_reason
        if technical_reason and telegram_reason:
            reason = f"{technical_reason} | {telegram_reason}"
        if reason:
            priority = calculate_priority_score(candidate, market_bias, is_etf)
            rejected.append((priority, candidate, reason))

    if not rejected:
        return None

    rejected.sort(key=lambda item: item[0], reverse=True)
    priority, candidate, reason = rejected[0]
    print(
        f"  👀 Meilleur candidat non admis ({'ETF' if is_etf else 'STOCK'}) : "
        f"{candidate['ticker']} | priorité {priority:.2f} | {reason}",
        flush=True
    )
    return candidate, reason


def _watch_reason_english(reason):
    """Translate the scanner's French rejection details for Telegram."""
    translations = {
        "SL structurel hors bornes MAX": "Structural stop loss exceeds the maximum limit",
        "SL structurel indisponible/invalide": "Structural stop loss is unavailable or invalid",
        "Horizon effectif <= 0; aucun TP réaliste": "Effective horizon is zero or less; no realistic take profit",
        "SL trop large pour l'horizon restant": "Stop loss is too wide for the remaining time horizon",
        "R/R final inférieur au minimum": "Final risk/reward is below the minimum",
        "TP supérieur au plafond ATR": "Take profit exceeds the ATR cap",
        "Premier obstacle trop proche: distance TP nette inférieure au plancher R/R": "First obstacle is too close: net take-profit distance is below the minimum risk/reward threshold",
        "Premier obstacle trop loin: distance TP nette supérieure au plafond admissible": "First obstacle is too far: net take-profit distance exceeds the allowed maximum",
    }
    translated = reason
    for french, english in translations.items():
        translated = translated.replace(french, english)
    translated = translated.replace("priorité", "priority")
    translated = translated.replace("Direction ", "Direction ")
    translated = translated.replace("non admise : stratégie LONG only.", "is not allowed: LONG-only strategy.")
    translated = translated.replace("Combinaison Verdict/Conviction", "Verdict/Conviction combination")
    translated = translated.replace("non couverte par les règles d'admissibilité Telegram.", "is not covered by Telegram eligibility rules.")
    translated = translated.replace("Verdict ", "Verdict ")
    translated = translated.replace("non admissible pour Telegram", "is not eligible for Telegram")
    translated = translated.replace("verdicts autorisés : Strong/Favorable", "allowed verdicts: Strong/Favorable")
    translated = translated.replace("Conviction Low :", "Low conviction:")
    translated = translated.replace("critères verts (minimum requis :", "green criteria (minimum required:")
    return translated


def _build_watch_only_section(stocks_results, etfs_results, market_bias):
    """Construit la section de surveillance à partir des meilleurs rejets Telegram."""
    diagnostic_stocks = [c for c in WATCH_ONLY_CANDIDATES if c.get("instrument_type") == "stock"]
    diagnostic_etfs = [c for c in WATCH_ONLY_CANDIDATES if c.get("instrument_type") == "etf"]
    best_stock = _best_non_admitted_candidate(list(stocks_results) + diagnostic_stocks, False, market_bias)
    best_etf = _best_non_admitted_candidate(list(etfs_results) + diagnostic_etfs, True, market_bias)

    if best_stock is None and best_etf is None:
        return ""

    parts = [
        "<b>Setups to Watch — Indicative Levels</b>\n",
        "Watch only. Replacement levels are indicative and do not approve the setup for Telegram.\n",
    ]

    watch_candidates = []
    if best_stock is not None:
        watch_candidates.append((best_stock[0], best_stock[1], False))
    if best_etf is not None:
        watch_candidates.append((best_etf[0], best_etf[1], True))

    for index, (candidate, reason, is_etf) in enumerate(watch_candidates):
        verdict, conviction = _grade(candidate, market_bias)
        entry = float(candidate.get("price") or 0.0)
        tp_pct = candidate.get("tp_pct")
        if candidate.get("watch_rejection_stage") in {"TP_STRUCTURE", "RR_MIN", "TP_ATR_CAP"}:
            # A TP logged on a rejection path is diagnostic, not a validated target.
            tp_pct = None
        sl_pct = candidate.get("sl_pct")
        if candidate.get("watch_rejection_stage") in {"SL_STRUCTURE", "SL_BOUNDS", "SL_HORIZON_MAX"}:
            # A stop logged on a rejection path is not a validated technical SL.
            sl_pct = None
        sl_kind = "Technical" if sl_pct is not None else "Indicative"
        tp_kind = "Technical" if tp_pct is not None else "Indicative"
        # Fallback levels are created only for the one or two candidates already
        # selected for this watch section. They never flow back into trading lists.
        if sl_pct is None and entry > 0:
            atr_pct = candidate.get("atr_pct")
            atr_pct = float(atr_pct) if isinstance(atr_pct, (int, float)) and atr_pct > 0 else 1.0
            sl_pct = max(float(TECH_STRUCTURE_CONFIG.get("min_sl_pct", 0.35)), min(1.50, atr_pct * 0.50))
        if tp_pct is None and sl_pct is not None:
            rr_by_verdict = {"Strong": 2.0, "Favorable": 1.75, "Mixed": 1.50}
            conviction_mult = {"High": 1.0, "Moderate": 0.9, "Low": 0.8}
            rr_target = rr_by_verdict.get(verdict, 1.5) * conviction_mult.get(conviction, 0.8)
            spread_pct = float(candidate.get("spread_pct") or 0.0)
            tp_pct = float(sl_pct) * rr_target + spread_pct
            # Keep the indicative target under any known session horizon cap.
            horizon_cap = candidate.get("plafond_horizon_pct")
            if isinstance(horizon_cap, (int, float)) and horizon_cap > 0:
                tp_pct = min(tp_pct, float(horizon_cap))
            tp_pct = max(0.01, tp_pct)
        if sl_pct is not None:
            candidate_sl_price = round(entry * (1.0 - float(sl_pct) / 100.0), 2)
        else:
            candidate_sl_price = None
        if tp_pct is not None:
            candidate_tp_price = round(entry * (1.0 + float(tp_pct) / 100.0), 2)
        else:
            candidate_tp_price = None
        tp_price = candidate_tp_price
        sl_price = candidate_sl_price
        rr = (float(tp_pct) / float(sl_pct)) if tp_pct is not None and sl_pct is not None and float(sl_pct) > 0 else None

        if is_etf:
            instrument_label = "INVERSE ETF" if candidate.get("is_inverse_etf", False) else "ETF"
            parts.append(f"\n📊 <b>{instrument_label} — {candidate['ticker']}</b>\n")
            parts.append(f"• Technical Score: {candidate.get('score', 'N/A')}/5\n")
        else:
            parts.append(f"\n📈 <b>STOCK — {candidate['ticker']}</b>\n")

        parts.append(f"• Verdict: {verdict}\n")
        parts.append(f"• Conviction: {conviction}\n")
        sl_display = f"${format_price(sl_price)} ({sl_kind})" if sl_price is not None else "N/A"
        tp_display = f"${format_price(tp_price)} ({tp_kind})" if tp_price is not None else "N/A"
        rr_display = f"{rr:.2f}" if rr is not None else "N/A"
        parts.append(
            f"🎯 Entry: ${format_price(entry)}    🛑 Stop Loss: {sl_display}\n"
        )
        parts.append(
            f"💰 Take Profit: {tp_display}   ⚖️ Risk/Reward: {rr_display}\n"
        )
        if index < len(watch_candidates) - 1:
            parts.append("\n━━━━━━━━━━━━━━━━━\n")

    return "\n" + "".join(parts).rstrip() + "\n"


def requote_selected(selected_items):
    """v4.5 — re-cote les setups retenus juste avant l'envoi (au plus 2 appels).
    N'altère ni l'entrée ni le SL/TP : renseigne price_now / drift_pct pour
    que le log signale une dérive de prix depuis le scan (le message Telegram est inchangé)."""
    if not ROBUST_CONFIG.get("requote_before_send", True):
        return
    for data, _is_etf in selected_items:
        try:
            info = yf.Ticker(data["ticker"], session=HTTP_SESSION).info
            p = info.get("regularMarketPrice") or info.get("currentPrice")
            if p and data.get("price", 0) > 0:
                data["price_now"] = float(p)
                data["drift_pct"] = (float(p) - data["price"]) / data["price"] * 100.0
        except Exception:
            _note_error("requote")

def _fmt_min(total):
    return f"{total // 60:02d}:{total % 60:02d}"

def wait_until_minute(target_total_min):
    """v4.5 — attend jusqu'à l'heure cible (minutes depuis minuit, heure de
    Montréal). Contrairement à wait_until_target, ne reporte JAMAIS la cible
    de 60 minutes quand elle est déjà passée."""
    now = datetime.now(MONTREAL_TZ)
    cur = now.hour * 60 + now.minute
    print(f"⏳ Attente jusqu'à {_fmt_min(target_total_min)}... ({target_total_min - cur} min)", flush=True)
    last_heartbeat = datetime.now(MONTREAL_TZ)
    while True:
        now = datetime.now(MONTREAL_TZ)
        if now.hour * 60 + now.minute >= target_total_min:
            return
        time.sleep(30)
        now = datetime.now(MONTREAL_TZ)
        if (now - last_heartbeat).total_seconds() >= 60:
            remaining = target_total_min - (now.hour * 60 + now.minute)
            print(f"💤 ... encore {remaining} min avant {_fmt_min(target_total_min)} — en attente LIVE", flush=True)
            last_heartbeat = now

def run_scan(now, session, slot_min=None):
    """v4.5 — un scan complet, extrait de main() pour pouvoir être isolé par un
    try/except : une erreur ici n'empêche plus les créneaux suivants."""
    print(f"\n▶️ ===== DÉBUT SCAN {now.strftime('%H:%M')} (session {session}) =====", flush=True)
    print(f"📊 Scan à {now.strftime('%H:%M')} (session {session}, créneau {_fmt_min(slot_min) if slot_min is not None else 'non précisé'})", flush=True)
    t_scan0 = time.time()
    _reset_data_errors()
    TP_SL_DIAGNOSTICS.clear()
    WATCH_ONLY_CANDIDATES.clear()
    _RS_CACHE.clear()
    global _RS_BENCHMARK_CACHE
    _RS_BENCHMARK_CACHE = None

    print("\n🧭 ================================", flush=True)
    print("🧭 DÉTECTION DE RÉGIME DE MARCHÉ", flush=True)
    print("🧭 ================================", flush=True)
    regime = detect_market_regime(verbose=True)
    market_bias = regime["bias"]
    t_regime = time.time()
    n_rss = refresh_rss_cache()
    print(f"📰 Cache RSS : {n_rss} articles < 6 h", flush=True)

    stocks_reject = _reset_reject_stats()
    stocks_results = []
    # En Risk-off, garder les actions pour leur force relative et remplacer
    # intégralement l'univers ETF standard par les 20 inversés validés.
    risk_off = _clean_bias(market_bias) == "Risk-off"
    active_stocks = STOCK_TICKERS
    active_etfs = INVERSE_ETF_TICKERS if risk_off else ETF_TICKERS
    print(f"🧭 Univers ETF actif: {'Inverse ETFs (Risk-off)' if risk_off else 'ETFs standards'} ({len(active_etfs)})", flush=True)
    for ticker in active_stocks:
        print(f"  - {ticker}:", flush=True)
        data = analyze_stock(ticker, regime=regime, verbose=True, reject_stats=stocks_reject, session=session, slot_min=slot_min)
        if data:
            stocks_results.append(data)
            l2_display = f"L2:{data.get('synthetic_l2_score', 50):.0f}"
            rs_log = (f"RS20:{data.get('rs20'):+.2f}pp / RS5:{data.get('rs5'):+.2f}pp ({data.get('rs_date')})"
                      if data.get("rs_valid") else "RS:n/d")
            print(f"    ✅ Score {data['score']}/7 | {data['direction']} | TP: {data['tp_pct']}% [{data.get('tp_source','')}] | SL: {data['sl_pct']}% | RVOL: {data.get('rvol_intraday')} | {rs_log} | {l2_display}", flush=True)
        else:
            print("    ❌", flush=True)
    _print_reject_stats(stocks_reject, "STOCKS")
    t_stocks = time.time()

    etfs_reject = _reset_reject_stats()
    etfs_results = []
    for ticker in active_etfs:
        print(f"  - {ticker}...", end=" ", flush=True)
        data = analyze_etf(ticker, regime=regime, reject_stats=etfs_reject, session=session, slot_min=slot_min)
        if data:
            etfs_results.append(data)
            l2_display = f"L2:{data.get('synthetic_l2_score', 50):.0f}"
            print(f"✅ Score {data['score']}/5 | {data['direction']} | TP: {data['tp_pct']}% [{data.get('tp_source','')}] | SL: {data['sl_pct']}% | RVOL: {data.get('rvol_intraday')} | {l2_display}", flush=True)
        else:
            print("❌", flush=True)
    _print_reject_stats(etfs_reject, "ETFS")
    t_etfs = time.time()
    _save_tp_sl_diagnostics()
    _print_data_errors()

    ages = sorted(r["quote_age_min"] for r in (stocks_results + etfs_results) if r.get("quote_age_min") is not None)
    if ages:
        print(f"🕒 Âge des cotes (candidats) : min {ages[0]:.0f} | médiane {ages[len(ages)//2]:.0f} | max {ages[-1]:.0f} min", flush=True)

    print(f"🧠 SYNTHETIC L2 déjà intégré au pipeline (calculé pré-calibration TP).", flush=True)

    # Admissibilité Telegram :
    # - Strong/Favorable High ou Moderate : priorité normale.
    # - Strong/Low >=3/5 : pleinement admissible, sans condition de repli.
    # - Favorable/Low >=3/5 : activé seulement si aucun High/Moderate
    #   n'est présent dans la sélection finale prioritaire.
    (stocks_primary, etfs_primary,
     stocks_fallback, etfs_fallback) = _filter_telegram_eligible(
        stocks_results, etfs_results, market_bias
    )
    selected_items = _select_top_candidates_with_diversity_rules(
        stocks_primary, etfs_primary, market_bias
    )

    selected_high_moderate = any(
        _grade(candidate, market_bias)[1] in ("High", "Moderate")
        for candidate, _is_etf in selected_items
    )
    if not selected_high_moderate and (stocks_fallback or etfs_fallback):
        print(
            "  🔓 Aucun Strong/Favorable High ou Moderate sélectionné : "
            "activation du repli Favorable/Low (>=3/5).",
            flush=True
        )
        selected_items = _select_top_candidates_with_diversity_rules(
            stocks_primary + stocks_fallback,
            etfs_primary + etfs_fallback,
            market_bias
        )
    elif selected_high_moderate:
        print(
            "  🔒 Favorable/Low exclu du choix final : au moins un "
            "Strong/Favorable High ou Moderate a été sélectionné.",
            flush=True
        )

    requote_selected(selected_items)   # v4.5 — R6
    for _d, _e in selected_items:      # v4.7 : information dans les LOGS uniquement (messages Telegram inchangés)
        _age, _dr = _d.get("quote_age_min"), _d.get("drift_pct")
        if _age is None and _dr is None:
            continue
        _flags = []
        if _age is not None and _age >= ROBUST_CONFIG.get("quote_warn_after_min", 20):
            _flags.append(f"cote âgée de {_age:.0f} min")
        if _dr is not None and abs(_dr) >= ROBUST_CONFIG.get("drift_warn_pct", 0.30):
            _flags.append(f"dérive {_dr:+.2f}% depuis le scan (prix actuel {_d.get('price_now', 0):.2f})")
        _age_txt = f"{_age:.0f} min" if _age is not None else "n/d"
        _dr_txt = f"{_dr:+.2f}%" if _dr is not None else "n/d"
        print(f"  🕒 {_d['ticker']}: âge de cote {_age_txt} | dérive depuis le scan {_dr_txt}" + (" ⚠️ " + ", ".join(_flags) if _flags else ""), flush=True)

    # v4.6 — Q3 : répartition Verdict x Conviction des candidats (calibration)
    grades = {}
    tiers = {}
    for cand in stocks_results + etfs_results:
        v, c = _grade(cand, market_bias)
        grades[f"{v}/{c}"] = grades.get(f"{v}/{c}", 0) + 1
        pct, _r = compute_position_size_pct(v, c, "1/1")
        tiers[f"{pct:.0f}%"] = tiers.get(f"{pct:.0f}%", 0) + 1
    if grades:
        print("📈 Candidats par Verdict/Conviction : " + " ".join(f"{k}={n}" for k, n in sorted(grades.items())), flush=True)
        print("📐 Sizing théorique par paliers (simulation rang 1/1, non exécuté) : " + " ".join(f"{k}={n}" for k, n in sorted(tiers.items(), reverse=True)), flush=True)

    now_scan = datetime.now(MONTREAL_TZ)
    header = (
        "🤖 <b>NorthSentinel CA Only</b>™\n"
        "<i>Canadian intraday trading signals. Stocks & Inverse ETFs. Long only. Manual execution.</i>\n"
        f"📅 {now_scan.strftime('%Y-%m-%d %H:%M')} (Montreal) | Scanned: {len(active_stocks)} Stocks, {len(active_etfs)} {'Inverse ETFs' if risk_off else 'ETFs'}\n"
        f"Capital: ${CAPITAL:,.0f} (Paper Trading Account)\n"
        "═══════════════════════\n\n"
    )
    msg = header

    if selected_items:
        total_selected = len(selected_items)
        for idx, (selected, is_etf) in enumerate(selected_items, start=1):
            rank = f"{idx}/{total_selected}"
            msg += build_setup_message(
                selected, is_etf=is_etf, bias=market_bias, rank=rank, regime=regime
            )
            _v, _c = _grade(selected, market_bias)
            _pct, _why = compute_position_size_pct(_v, _c, rank)
            print(f"  📐 {selected['ticker']}: {_why} / conviction {_c} / rang {rank} → taille {_pct:.0f}%", flush=True)
            if idx < total_selected:
                msg += "\n"
    else:
        regime_name = regime.get("regime", "Unknown")
        volatility = regime.get("volatility", "Normal")
        adx = regime.get("adx")
        adx_display = f"{adx:.1f}" if isinstance(adx, (int, float)) else "N/A"
        msg += "ℹ️ <b>No setup selected for Telegram in this scan.</b>\n"
        msg += f"  🧭 Regime: {regime_name} | Vol: {volatility} | ADX: {adx_display}\n"
        msg += f"  Market Bias: {market_bias}\n"
        msg += f"  Tickers evaluated: {len(active_stocks)} stocks, {len(active_etfs)} {'inverse ETFs' if risk_off else 'ETFs'}\n"
        if risk_off:
            msg += "  No candidates met the required technical, relative-strength, and Verdict/Conviction criteria.\n"
        else:
            msg += "  No candidates met the required technical and Verdict/Conviction criteria.\n"

        # Section informative uniquement : elle ne participe jamais à la sélection.
        msg += _build_watch_only_section(stocks_results, etfs_results, market_bias)

    msg += "\n━━━━━━━━━━━━━━━━━\n\n"
    msg += "<i>Informational automated signal. Not financial or trading advice.</i>"
    send_telegram(msg)
    t_end = time.time()
    print(
        f"⏱️ Durée scan : régime {t_regime - t_scan0:.0f}s | stocks (+RSS) {t_stocks - t_regime:.0f}s | "
        f"ETFs {t_etfs - t_stocks:.0f}s | sélection+Telegram {t_end - t_etfs:.0f}s | "
        f"TOTAL {t_end - t_scan0:.0f}s",
        flush=True
    )
    print(f"⏹️ ===== FIN SCAN {now.strftime('%H:%M')} — prochain créneau en attente LIVE =====", flush=True)

def main():
    now = datetime.now(MONTREAL_TZ)
    heure = now.hour
    minute = now.minute

    if is_ca_market_closed(now):
        print("🏖️ Marché CA fermé – Arrêt.", flush=True)
        return

    early_close = is_early_close(now)
    early_hour = get_early_close_hour(now) if early_close else None
    if early_close:
        print(f"⚠️ Fermeture anticipée – Marché ferme à {early_hour}:00 ET.", flush=True)

    if 9 <= heure <= 11 and (heure < 11 or minute <= 35):
        session = "morning"
        scan_hours = [9, 10, 11]
        scan_minutes = [45, 30, 15]
        print("☀️ Session MATIN détectée – Scans à 09:45, 10:30, 11:15.", flush=True)
    elif 14 <= heure <= 15 and (heure < 15 or minute <= 15):
        session = "afternoon"
        if early_close and early_hour is not None and early_hour <= 14:
            print(f"🌙 Session PM annulée – early close à {early_hour}:00 ET.", flush=True)
            if IS_MANUAL_RUN:
                msg = (
                    "🤖 <b>NorthSentinel CA Only</b>™\n"
                    "<i>Early close at " + str(early_hour) + ":00 ET – No PM session today.</i>\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    "<i>Informational automated signal. Not financial or trading advice.</i>"
                )
                send_telegram(msg)
            return
        scan_hours = [14, 15]
        scan_minutes = [0, 0]
        print("🌙 Session APRÈS-MIDI détectée – Scans à 14:00, 15:00.", flush=True)
    else:
        print(f"⏰ Hors plage horaire ({now.strftime('%H:%M')}) – Arrêt.", flush=True)
        if IS_MANUAL_RUN:
            msg = (
                "🤖 <b>NorthSentinel CA Only</b>™\n"
                "<i>Canadian intraday trading signals. Stocks & Inverse ETFs. Long only. Manual execution.</i>\n"
                f"<i>📅 {now.strftime('%Y-%m-%d %H:%M')} (Montreal)</i>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "⏰ Manual run triggered outside trading hours.\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "<i>Informational automated signal. Not financial or trading advice.</i>"
            )
            send_telegram(msg)
        return

    # v4.5 — R5 : planification par créneaux avec rattrapage
    slots = [h * 60 + m for h, m in zip(scan_hours, scan_minutes)]
    grace = int(SCHED_CONFIG.get("catchup_grace_min", 12))
    done = set()
    print(f"🗓️ Créneaux : {', '.join(_fmt_min(x) for x in slots)} (rattrapage jusqu'à {grace} min de retard)", flush=True)

    while True:
        now = datetime.now(MONTREAL_TZ)
        cur = now.hour * 60 + now.minute
        flat_h, flat_m = get_intraday_flat_cutoff(now)
        flat_cutoff = flat_h * 60 + flat_m
        if cur >= flat_cutoff:
            print(f"⏹️ Cutoff intraday atteint ({flat_h:02d}:{flat_m:02d} ET): aucun nouveau scan; toute position doit déjà être clôturée.", flush=True)
            break

        for sl in slots:
            if sl not in done and cur > sl + grace:
                done.add(sl)
                print(f"⚠️ Créneau {_fmt_min(sl)} MANQUÉ (il est {now.strftime('%H:%M')}, au-delà de {grace} min de rattrapage).", flush=True)
                if SCHED_CONFIG.get("notify_missed_slot", False):
                    send_telegram(
                        "🤖 <b>NorthSentinel CA Only</b>™\n"
                        f"<i>⚠️ Scan slot {_fmt_min(sl)} skipped — bot woke up at {now.strftime('%H:%M')} (ET), "
                        f"beyond the {grace}-min catch-up window.</i>\n"
                        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                        "<i>Informational automated signal. Not financial or trading advice.</i>"
                    )

        pending = [x for x in slots if x not in done]
        if not pending:
            print("⏹️ Tous les créneaux sont traités – Fin de session.", flush=True)
            send_session_end_message(now, session)
            break

        nxt = pending[0]
        if cur < nxt:
            print(f"⏳ Attente LIVE jusqu'au scan {_fmt_min(nxt)} — le LIVE reste actif.", flush=True)
            wait_until_minute(nxt)
            continue

        done.add(nxt)
        late = cur - nxt
        if late > 0:
            print(f"🔁 Rattrapage du créneau {_fmt_min(nxt)} (démarrage avec {late} min de retard).", flush=True)
        try:
            run_scan(now, session, slot_min=nxt)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"❌ Scan {_fmt_min(nxt)} interrompu : {type(e).__name__}: {e} — passage au créneau suivant.", flush=True)
            if SCHED_CONFIG.get("notify_scan_failure", False):
                send_telegram(
                    "🤖 <b>NorthSentinel CA Only</b>™\n"
                    f"<i>⚠️ Scan {_fmt_min(nxt)} failed ({type(e).__name__}). The next slot will still run.</i>\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    "<i>Informational automated signal. Not financial or trading advice.</i>"
                )

if __name__ == "__main__":
    main()

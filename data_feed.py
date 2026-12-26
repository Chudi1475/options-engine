"""Market data with two backends: yfinance and Alpaca."""

import os
from datetime import datetime, time, timedelta
from time import monotonic as _monotonic
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

ET = ZoneInfo("America/New_York")

# Issue #53: latest_price runs every poll, so a stuck Alpaca failure is logged
# once per (symbol, error type) per window instead of never or every 15s.
FALLBACK_LOG_EVERY_S = 15 * 60
_FALLBACK_LOGGED = {}
_clock = _monotonic


def _note_fallback(yf_symbol: str, err: Exception) -> None:
    key = (yf_symbol, type(err).__name__)
    now_s = _clock()
    last = _FALLBACK_LOGGED.get(key)
    if last is not None and now_s - last < FALLBACK_LOG_EVERY_S:
        return
    _FALLBACK_LOGGED[key] = now_s
    print(f"alpaca latest_price failed for {yf_symbol}, using yfinance "
          f"(may be delayed): {type(err).__name__}: {err}")
ALPACA_DATA = "https://data.alpaca.markets"


def _completed(df: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Keep only bars whose 5-minute window has fully closed, today only,
    regular session only."""
    if df is None or df.empty:
        return df
    cutoff = now - timedelta(minutes=5)
    df = df[df.index <= cutoff]
    df = df[df.index.date == now.date()]
    return df[(df.index.time >= time(9, 30)) & (df.index.time < time(16, 0))]


def yf_today_bars(yf_symbol: str, now: datetime):
    # Fix 1: Pass group_by and explicitly flatten columns to prevent Multi-Index errors
    df = yf.download(yf_symbol, period="1d", interval="5m",
                     progress=False, auto_adjust=False, group_by="ticker")
    if df is None or df.empty:
        return None
    
    # Clean up multi-index columns if they exist
    if isinstance(df.columns, pd.MultiIndex):
        if yf_symbol in df.columns.levels[0]:
            df = df[yf_symbol] # Isolate the target ticker slice
        else:
            df.columns = df.columns.get_level_values(0)
            
    df.index = df.index.tz_convert(ET)
    df = _completed(df, now)
    return df if df is not None and not df.empty else None


def yf_latest_price(yf_symbol: str):
    try:
        df = yf.download(yf_symbol, period="1d", interval="1m",
                         progress=False, auto_adjust=False, group_by="ticker")
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex) and yf_symbol in df.columns.levels[0]:
            df = df[yf_symbol]
        # the last 1m row is often NaN (minute still forming). NaN slips past
        # the monitor's None fallback and its 10% guard, so hand back the last
        # real print, or None, which every caller already handles.
        closes = pd.to_numeric(df["Close"], errors="coerce")
        closes = closes[closes.map(lambda v: v == v and abs(v) != float("inf"))]
        return float(closes.iloc[-1]) if len(closes) else None
    except Exception:
        return None


class AlpacaREST:
    def __init__(self, key: str, secret: str):
        self.headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        # one connection reused across calls. A bare requests.get opens a new
        # TLS connection every time: measured 0.52 to 0.58 s per call against
        # about 0.05 s on a reused session, and the bot makes several a cycle.
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def _get(self, url, params):
        return self.session.get(url, params=params, timeout=10)

    def today_bars_5m(self, symbol: str, now: datetime):
        start = now.replace(hour=9, minute=30, second=0, microsecond=0)
        r = self._get(
            f"{ALPACA_DATA}/v2/stocks/{symbol}/bars",
            {"timeframe": "5Min", "start": start.isoformat(),
             "feed": "iex", "adjustment": "raw", "limit": 1000})
        r.raise_for_status()
        bars = r.json().get("bars") or []
        if not bars:
            return None
        df = pd.DataFrame({
            "Open": [b["o"] for b in bars],
            "High": [b["h"] for b in bars],
            "Low": [b["l"] for b in bars],
            "Close": [b["c"] for b in bars],
            "Volume": [b["v"] for b in bars],
        }, index=pd.DatetimeIndex([pd.Timestamp(b["t"]) for b in bars]).tz_convert(ET))
        df = _completed(df, now)
        return df if not df.empty else None

    def latest_trade(self, symbol: str):
        r = self._get(f"{ALPACA_DATA}/v2/stocks/{symbol}/trades/latest",
                      {"feed": "iex"})
        r.raise_for_status()
        tr = r.json()["trade"]
        try:
            ts = pd.Timestamp(tr["t"]).tz_convert(ET)
        except (KeyError, TypeError, ValueError):
            ts = None
        return float(tr["p"]), ts

    def latest_price(self, symbol: str):
        return self.latest_trade(symbol)[0]


class DataFeed:
    def __init__(self):
        key = os.environ.get("ALPACA_API_KEY", "").strip()
        secret = os.environ.get("ALPACA_API_SECRET", "").strip()
        
        # Fix 3: Ensure placeholder variables aren't blocking initialization
        if key and secret and "YOUR_" not in key.upper():
            self.alpaca = AlpacaREST(key, secret)
        else:
            self.alpaca = None

    def backend_for(self, yf_symbol: str) -> str:
        if self.alpaca and not yf_symbol.startswith("^"):
            return "alpaca (real-time)"
        return "yfinance (~1 min delay)"

    def today_bars(self, yf_symbol: str, now: datetime):
        """Today's completed 5m bars, ET index. None if no data yet."""
        # Fix 2: Skip Alpaca on weekends (Saturday=5, Sunday=6) to conserve API load
        is_weekend = now.weekday() >= 5
        
        if self.alpaca and not yf_symbol.startswith("^") and not is_weekend:
            try:
                bars = self.alpaca.today_bars_5m(yf_symbol, now)
                if bars is not None:
                    return bars
            except Exception as e:
                # Log the error tracking explicitly instead of hiding it silently
                print(f"⚠️ Alpaca failed, falling back to yfinance: {e}")
                pass
        return yf_today_bars(yf_symbol, now)

    def latest_price(self, yf_symbol: str):
        # `now` was read here without ever being defined, so with Alpaca keys
        # set every stock price read raised NameError and the position monitor
        # died on SPY, QCOM and TSLA from 2026-09-15 on. Index symbols short
        # circuited before the bad name, which is why SPX kept tracking.
        is_weekend = datetime.now(ET).weekday() >= 5
        if self.alpaca and not yf_symbol.startswith("^") and not is_weekend:
            try:
                return self.alpaca.latest_price(yf_symbol)
            except Exception as e:
                _note_fallback(yf_symbol, e)
        return yf_latest_price(yf_symbol)

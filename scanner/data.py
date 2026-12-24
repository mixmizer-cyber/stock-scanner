"""ดึงราคารายวันจาก Yahoo Finance (yfinance) แบบแบ่งก้อน"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from .config import DOWNLOAD_CHUNK, MARKET_INFO, PRICE_PERIOD, market_of

COLS = ["Open", "High", "Low", "Close", "Volume"]


def _clean(df: pd.DataFrame):
    if df is None or df.empty:
        return None
    df = df[[c for c in COLS if c in df.columns]].dropna(subset=["Close", "Open", "High", "Low"])
    if len(df.columns) < 5 or df.empty:
        return None
    df = df.copy()
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def drop_incomplete_bar(df: pd.DataFrame, market: str, now_utc=None) -> pd.DataFrame:
    """ตัดแท่งของ "วันนี้" ออก ถ้าตลาดนั้นยังไม่ปิด (กัน Yahoo ส่งแท่งที่ยังวิ่งอยู่มา)"""
    now_utc = now_utc or datetime.now(timezone.utc)
    info = MARKET_INFO[market]
    now = now_utc.astimezone(ZoneInfo(info["tz"]))
    if len(df) and df.index[-1].date() == now.date() and (now.hour, now.minute) < info["close"]:
        return df.iloc[:-1]
    return df


def download_prices(tickers, period: str = PRICE_PERIOD, now_utc=None, log=print) -> dict:
    import yfinance as yf

    out = {}
    tickers = list(dict.fromkeys(tickers))
    for s in range(0, len(tickers), DOWNLOAD_CHUNK):
        chunk = tickers[s:s + DOWNLOAD_CHUNK]
        raw = None
        for attempt in range(2):
            try:
                raw = yf.download(chunk, period=period, interval="1d", group_by="ticker",
                                  auto_adjust=True, progress=False, threads=True)
                break
            except Exception as e:  # noqa: BLE001
                log(f"  ดึงข้อมูลก้อน {s//DOWNLOAD_CHUNK+1} ครั้งที่ {attempt+1} ไม่สำเร็จ: {e}")
        if raw is None or raw.empty:
            continue
        multi = isinstance(raw.columns, pd.MultiIndex)
        for t in chunk:
            try:
                part = raw[t] if multi else raw
            except KeyError:
                continue
            df = _clean(part)
            if df is None:
                continue
            df = drop_incomplete_bar(df, market_of(t), now_utc)
            if len(df):
                out[t] = df
    return out

"""รายชื่อหุ้นที่สแกน

- สหรัฐ: พยายามดึง S&P500 + Nasdaq-100 จาก Wikipedia ทุกครั้ง ถ้าไม่ได้จะใช้ไฟล์ data/universe/us.txt
- ตลาดอื่น: อ่านจากไฟล์ data/universe/<market>.txt (หนึ่งบรรทัดต่อหนึ่ง ticker รูปแบบ Yahoo)
  และ data/universe/<market>_extra.txt (รายชื่อที่คุณเพิ่มเอง ระบบจะไม่เขียนทับ)
"""
import io

import pandas as pd
import requests

from .config import UNIVERSE_DIR, market_of

UA = {"User-Agent": "Mozilla/5.0 (compatible; stock-scanner/1.0)"}


def read_list(path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        t = line.split("#")[0].strip()
        if t:
            out.append(t)
    return out


def _wiki_tables(url):
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    return pd.read_html(io.StringIO(r.text))


def fetch_us(log=print):
    syms = []
    try:
        for t in _wiki_tables("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"):
            if "Symbol" in t.columns:
                syms += t["Symbol"].astype(str).tolist()
                break
        for t in _wiki_tables("https://en.wikipedia.org/wiki/Nasdaq-100"):
            col = next((c for c in ("Ticker", "Symbol") if c in t.columns), None)
            if col and len(t) >= 90:
                syms += t[col].astype(str).tolist()
                break
    except Exception as e:  # noqa: BLE001
        log(f"  ดึงรายชื่อสหรัฐจาก Wikipedia ไม่ได้ ใช้ไฟล์สำรองแทน ({e})")
        return []
    syms = [s.strip().replace(".", "-") for s in syms if s and s.strip() and s.strip() != "nan"]
    return list(dict.fromkeys(syms))


def load_universe(markets, refresh=True, log=print) -> dict:
    """คืน {market: [tickers]}"""
    result = {}
    for m in markets:
        base_file = UNIVERSE_DIR / f"{m.lower()}.txt"
        tickers = read_list(base_file)
        if m == "US" and refresh:
            fresh = fetch_us(log)
            if len(fresh) >= 400:
                tickers = fresh
                base_file.write_text(
                    "# สร้างอัตโนมัติจาก Wikipedia (S&P500 + Nasdaq-100)\n" + "\n".join(fresh) + "\n",
                    encoding="utf-8")
        tickers += read_list(UNIVERSE_DIR / f"{m.lower()}_extra.txt")
        tickers = [t for t in dict.fromkeys(tickers) if market_of(t) == m]
        result[m] = tickers
    return result

"""ค่าตั้งต้นของระบบสแกน — แก้ตัวเลขที่นี่ได้เลย"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNIVERSE_DIR = ROOT / "data" / "universe"
WEB_DATA_DIR = ROOT / "docs" / "data"

TRACK_DAYS = 90  # ติดตามหุ้นที่ผ่านเงื่อนไข 3 เดือน (นับวันปฏิทินจากวันแรกที่เข้าเงื่อนไข)
PRICE_PERIOD = "18mo"  # ประวัติราคาที่ดึงมาคำนวณ (ต้องเกิน 252 แท่ง)
MIN_BARS = 130  # ต้องมีข้อมูลอย่างน้อยกี่แท่งจึงจะสแกน
DOWNLOAD_CHUNK = 60

# tz = เขตเวลาตลาด, close = เวลาปิดตลาด (บวกเผื่อเวลาข้อมูลอัปเดต) ใช้ตัดแท่งที่ยังไม่ปิด
# min_value = มูลค่าซื้อขายเฉลี่ย 20 วัน (ราคา x ปริมาณ) ขั้นต่ำเป็นสกุลเงินท้องถิ่น
MARKET_INFO = {
    "US": {"name": "สหรัฐ", "tz": "America/New_York", "close": (16, 10), "min_value": 5_000_000, "min_price": 1.0, "currency": "USD"},
    "TH": {"name": "ไทย", "tz": "Asia/Bangkok", "close": (16, 40), "min_value": 1_000_000, "min_price": 0.5, "currency": "THB"},
    "HK": {"name": "ฮ่องกง", "tz": "Asia/Hong_Kong", "close": (16, 15), "min_value": 20_000_000, "min_price": 0.5, "currency": "HKD"},
    "JP": {"name": "ญี่ปุ่น", "tz": "Asia/Tokyo", "close": (15, 35), "min_value": 300_000_000, "min_price": 50.0, "currency": "JPY"},
    "KR": {"name": "เกาหลี", "tz": "Asia/Seoul", "close": (15, 35), "min_value": 3_000_000_000, "min_price": 1000.0, "currency": "KRW"},
    "SG": {"name": "สิงคโปร์", "tz": "Asia/Singapore", "close": (17, 10), "min_value": 1_000_000, "min_price": 0.1, "currency": "SGD"},
}

DEFAULT_MARKETS = ["TH", "US", "HK", "JP", "KR", "SG"]


def market_of(ticker: str) -> str:
    t = ticker.upper()
    if t.endswith(".BK"):
        return "TH"
    if t.endswith(".HK"):
        return "HK"
    if t.endswith(".T"):
        return "JP"
    if t.endswith(".KS") or t.endswith(".KQ"):
        return "KR"
    if t.endswith(".SI"):
        return "SG"
    return "US"

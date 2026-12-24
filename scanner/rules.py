"""กฎสแกน TF D (กราฟรายวัน) ตามเนื้อหา "4 STEP by CHOKCHAI" และชุด TF D เตรียมเล่น

หมายเหตุสำคัญ: Yahoo Finance ไม่มีข้อมูลแยกวอลุ่มซื้อ/ขาย (Buy/Sell Volume Analysis)
จึงใช้ "แท่งเขียวใหญ่ + ปิดใกล้ high + วอลุ่มเกินค่าเฉลี่ย" แทนคำว่า "แรงซื้อชัด"
ทุกเกณฑ์ปรับได้ใน Params
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

SIGNAL_LABELS = {
    "TURN_START": "Step 1 จุดกลับตัวต้นรอบ",
    "PAUSE_1": "Step 2 พักตัวจังหวะ 1 (รอยกจังหวะ 2)",
    "BREAKOUT_PREP": "Step 3 ยกจ่อต้าน/เบรคไฮ เตรียมเล่น",
}


@dataclass
class Params:
    min_body_atr: float = 1.2      # ตัวแท่งเขียว >= กี่เท่าของ ATR14
    min_body_pct: float = 0.02     # ตัวแท่งเขียว >= กี่ % ของราคาปิด
    min_close_pos: float = 0.65    # ปิดอยู่ในส่วนบนของแท่ง (0-1)
    peak_vol_ratio: float = 2.0    # "วอลุ่มพีค" = วอลุ่ม >= กี่เท่าของเฉลี่ย 20 วัน
    breakout_vol_ratio: float = 1.8
    low_zone_max: float = 0.40     # โซนล่าง = ราคาอยู่ในช่วง 0-40% ของกรอบ 52 สัปดาห์
    dry_prior_days: int = 10
    dry_vol_ratio: float = 0.7     # วอลุ่ม 10 วันก่อนหน้า <= 0.7 ของค่าเฉลี่ยยาว
    prior_range_max: float = 0.25  # กรอบ 10 วันก่อนหน้าแคบกว่า 25% ของราคา
    pause_min_days: int = 2
    pause_max_days: int = 9
    pause_vol_ratio: float = 0.6   # วอลุ่มช่วงพักตัว <= 0.6 ของแท่งพีค
    pause_end_vol_ratio: float = 0.5
    resistance_days: int = 60
    near_res_low: float = 0.97     # ปิด >= 97% ของแนวต้าน (จ่อต้านหรือทะลุ)
    near_res_high: float = 1.08    # แต่ไม่เกิน 108% (ยังไม่วิ่งไกล)
    base_days: int = 40
    base_range_max: float = 0.45   # กรอบสะสม 40 วัน แคบกว่า 45% ของราคาเฉลี่ย


P = Params()


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    d = df[["Open", "High", "Low", "Close", "Volume"]].astype(float).copy()
    d["body"] = d.Close - d.Open
    d["rng"] = (d.High - d.Low).replace(0, np.nan)
    d["cpos"] = (d.Close - d.Low) / d["rng"]
    pc = d.Close.shift(1)
    tr = pd.concat([d.High - d.Low, (d.High - pc).abs(), (d.Low - pc).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean().shift(1)
    d["vma20"] = d.Volume.rolling(20).mean().shift(1)
    d["vratio"] = d.Volume / d["vma20"].replace(0, np.nan)
    return d


def _big_green(d: pd.DataFrame, i: int, p: Params = P) -> bool:
    r = d.iloc[i]
    vals = (r.body, r.atr, r.Close, r.cpos)
    if any(pd.isna(v) for v in vals):
        return False
    return bool(
        r.body > 0
        and r.body >= p.min_body_atr * r.atr
        and r.body / r.Close >= p.min_body_pct
        and r.cpos >= p.min_close_pos
    )


def _zone(d: pd.DataFrame):
    w = d.iloc[-252:]
    hi, lo = w.High.max(), w.Low.min()
    pos = (d.Close.iloc[-1] - lo) / (hi - lo) if hi > lo else 0.5
    label = "ล่าง" if pos < 0.33 else ("กลาง" if pos < 0.66 else "บน")
    return float(pos), label, float(hi)


def evaluate(df: pd.DataFrame, symbol: str, market: str, p: Params = P) -> list:
    """ประเมินแท่งล่าสุดของ df คืนรายการสัญญาณ (อาจว่าง)"""
    if df is None or len(df) < 130:
        return []
    d = prepare(df)
    n = len(d)
    i = n - 1
    last = d.iloc[i]
    if pd.isna(last.vratio) or pd.isna(last.atr):
        return []
    pos, zone, hi252 = _zone(d)
    date = str(d.index[-1].date())
    out = []

    def emit(sig, stop, note, resistance=None, vratio=None):
        out.append({
            "symbol": symbol,
            "market": market,
            "signal": sig,
            "label": SIGNAL_LABELS[sig],
            "date": date,
            "close": round(float(last.Close), 4),
            "vol_ratio": round(float(vratio if vratio is not None else last.vratio), 2),
            "zone": zone,
            "stop": round(float(stop), 4),
            "resistance": None if resistance is None else round(float(resistance), 4),
            "note": note,
        })

    today_green = _big_green(d, i, p)

    # ---- Step 1: จุดกลับตัวต้นรอบ (โซนล่าง, วอลุ่มแห้งมาก่อน, แท่งเขียวใหญ่วอลุ่มพีค)
    if today_green and last.vratio >= p.peak_vol_ratio and pos < p.low_zone_max and i >= 80:
        prior = d.iloc[i - p.dry_prior_days:i]
        base_vol = d.Volume.iloc[max(0, i - 110):i - p.dry_prior_days].mean()
        dry = base_vol > 0 and prior.Volume.mean() <= p.dry_vol_ratio * base_vol
        tight = (prior.High.max() - prior.Low.min()) / last.Close <= p.prior_range_max
        if dry and tight:
            emit("TURN_START", last.Low,
                 "แท่งเขียวใหญ่วอลุ่มพีคที่โซนล่าง หลังพักตัววอลุ่มแห้ง | อ้างอิง Stop Loss ใต้จุดกลับตัว")

    # ---- Step 3: ยกจ่อต้าน / เบรคไฮ เตรียมเล่น
    if today_green and last.vratio >= p.breakout_vol_ratio and i >= p.resistance_days + 1:
        res = d.High.iloc[i - p.resistance_days:i].max()
        base = d.iloc[i - p.base_days:i]
        base_range = (base.High.max() - base.Low.min()) / base.Close.mean()
        if p.near_res_low * res <= last.Close <= p.near_res_high * res and base_range <= p.base_range_max:
            broke = last.Close > res
            ath = res >= hi252 * 0.999
            tag = ("เบรคไฮ" if broke else "ยกจ่อแนวต้าน") + (" (ATH)" if ath else "")
            stop = res * 0.98 if broke else last.Low
            emit("BREAKOUT_PREP", stop,
                 f"{tag} กรอบสะสม {p.base_days} วัน วอลุ่ม {last.vratio:.1f} เท่า | อ้างอิง Stop Loss ใต้แนวต้าน/แท่งสัญญาณ",
                 resistance=res)

    # ---- Step 2: พักตัวจังหวะ 1 หลังแท่งพีค (รอยกจังหวะ 2)
    for k in range(p.pause_min_days + 1, p.pause_max_days + 2):
        j = n - k
        if j < 80:
            break
        if not (_big_green(d, j, p) and d.vratio.iloc[j] >= p.peak_vol_ratio):
            continue
        oj, cj, lj, vj = d.Open.iloc[j], d.Close.iloc[j], d.Low.iloc[j], d.Volume.iloc[j]
        post = d.iloc[j + 1:]
        if post.Low.min() < lj:
            continue
        if post.Close.min() < (oj + cj) / 2:
            continue
        if (post.High.max() - post.Low.min()) > (cj - oj):
            continue
        if post.Volume.mean() > p.pause_vol_ratio * vj:
            continue
        if post.Volume.iloc[-2:].mean() > p.pause_end_vol_ratio * vj:
            continue
        emit("PAUSE_1", post.Low.min(),
             f"พักตัว {len(post)} วัน วอลุ่มแห้งหลังแท่งพีค ({d.index[j].date()}) ยังยืนเหนือกลางแท่ง | อ้างอิง Stop Loss ใต้กรอบพักตัว",
             resistance=d.High.iloc[j:].max(), vratio=d.vratio.iloc[j])
        break

    return out


def passes_liquidity(df: pd.DataFrame, market: str, info: dict) -> bool:
    w = df.iloc[-20:]
    value = float((w.Close * w.Volume).mean())
    return value >= info["min_value"] and float(df.Close.iloc[-1]) >= info["min_price"]

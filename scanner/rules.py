"""กฎสแกน TF D (กราฟรายวัน) ตามเนื้อหา "4 STEP by CHOKCHAI" และชุด TF D เตรียมเล่น — แบบให้คะแนน

หลักการ
  1) ด่าน (gate)  = เงื่อนไขหลักของสัญญาณแบบผ่อน เช่น "วันนี้ต้องเป็นแท่งเขียว วอลุ่มเกิน 1.5 เท่า อยู่โซนไม่สูง"
                    ไม่ผ่านด่านถือว่าไม่ใช่รูปแบบนี้ ไม่ประเมินต่อ (กันสัญญาณมั่ว)
  2) เกณฑ์ (checks) = เงื่อนไขเต็มรูปแบบทีละข้อ มีน้ำหนัก ระบบบันทึก "ค่าจริง เทียบเกณฑ์ ผ่าน/ไม่ผ่าน"
  3) คะแนน = น้ำหนักที่ผ่าน / น้ำหนักรวม x 100   เกรด A = ผ่านครบทุกข้อ, B = 85-99, C = 70-84
     แสดงเฉพาะสัญญาณที่คะแนน >= Params.min_score (ค่าเริ่มต้น 70)

หมายเหตุสำคัญ: Yahoo Finance ไม่มีข้อมูลแยกวอลุ่มซื้อ/ขาย (Buy/Sell Volume Analysis)
จึงใช้ "แท่งเขียวใหญ่ + ปิดใกล้ high + วอลุ่มเกินค่าเฉลี่ย" แทนคำว่า "แรงซื้อชัด"
ทุกเกณฑ์ปรับได้ใน Params
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

SIGNAL_LABELS = {
    "CAPITULATION": "Step 1 กดแท่งแดงวอลุ่มพีคปลายขาลง",
    "TURN_START": "Step 1 จุดกลับตัวต้นรอบ (ยกแท่งเขียว)",
    "PAUSE_1": "Step 2 พักตัวจังหวะ 1 (รอยกจังหวะ 2)",
    "BREAKOUT_PREP": "Step 3 ยกจ่อต้าน/เบรคไฮ เตรียมเล่น",
    "CLEAR_SELLERS": "Step 4 เคลียร์เม่า แล้วยกแท่งเขียว",
}


@dataclass
class Params:
    # แท่งเทียน
    min_body_atr: float = 1.2      # ตัวแท่งใหญ่ >= กี่เท่าของ ATR14
    min_body_pct: float = 0.02     # ตัวแท่งใหญ่ >= กี่ % ของราคาปิด
    min_close_pos: float = 0.65    # แท่งเขียวต้องปิดอยู่ส่วนบนของแท่ง (0-1)
    max_red_close_pos: float = 0.35  # แท่งแดงกดลงต้องปิดส่วนล่างของแท่ง
    # วอลุ่ม
    trigger_vol_ratio: float = 1.5  # ด่าน: วอลุ่มวันนี้ >= กี่เท่าของเฉลี่ย 20 วัน
    peak_vol_ratio: float = 2.0     # เกณฑ์เต็ม "วอลุ่มพีค"
    breakout_vol_ratio: float = 1.8
    # โซนราคา (ตำแหน่งในกรอบ 52 สัปดาห์ 0-1)
    low_zone_max: float = 0.40
    gate_zone_max: float = 0.55     # ด่าน: ต้องไม่สูงกว่านี้
    # ฐานพักตัวก่อนยก
    dry_prior_days: int = 10
    dry_vol_ratio: float = 0.7
    prior_range_max: float = 0.25
    # ปลายขาลง
    down_days: int = 20
    down_pct: float = 0.10
    low_days: int = 60
    near_low: float = 1.03
    # พักตัวจังหวะ 1
    pause_min_days: int = 2
    pause_max_days: int = 9
    pause_vol_ratio: float = 0.6
    pause_end_vol_ratio: float = 0.5
    # เบรคไฮ
    resistance_days: int = 60
    near_res_low: float = 0.97
    near_res_high: float = 1.08
    gate_res_low: float = 0.90      # ด่าน: ปิดอยู่ระหว่าง 90%-120% ของแนวต้าน
    gate_res_high: float = 1.20
    base_days: int = 40
    base_range_max: float = 0.45
    # เคลียร์เม่า
    clear_min_days: int = 3
    clear_max_days: int = 25
    clear_pullback_min: float = 0.03
    # ความเสี่ยง และการแสดงผล
    max_stop_pct: float = 0.12      # Stop ห่างจากราคาปิดไม่เกินกี่ %
    min_score: int = 70


P = Params()


# ------------------------------------------------------------------ เครื่องมือ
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


def _chk(name, ok, value, need, w=1):
    return {"n": name, "ok": bool(ok), "v": value, "need": need, "w": w}


def _score(checks):
    tot = sum(c["w"] for c in checks)
    got = sum(c["w"] for c in checks if c["ok"])
    return int(round(100 * got / tot)) if tot else 0


def _grade(score, checks):
    if all(c["ok"] for c in checks):
        return "A"
    return "B" if score >= 85 else "C"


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


def _pos_at(d: pd.DataFrame, j: int) -> float:
    w = d.iloc[max(0, j - 251): j + 1]
    hi, lo = w.High.max(), w.Low.min()
    return float((d.Close.iloc[j] - lo) / (hi - lo)) if hi > lo else 0.5


def _zone(d: pd.DataFrame, i: int):
    pos = _pos_at(d, i)
    w = d.iloc[max(0, i - 251): i + 1]
    label = "ล่าง" if pos < 0.33 else ("กลาง" if pos < 0.66 else "บน")
    return pos, label, float(w.High.max())


def _risk_check(close, stop, p):
    r = (close - stop) / close
    return _chk(f"Stop ห่างไม่เกิน {p.max_stop_pct*100:.0f}%", r <= p.max_stop_pct,
                f"{r*100:.1f}%", f"≤{p.max_stop_pct*100:.0f}%", 1), r


def _green_body_checks(r, p, w_atr=2, w_pct=1, w_cpos=2):
    return [
        _chk("แท่งเขียวตัวใหญ่ (×ATR)", r.body >= p.min_body_atr * r.atr,
             f"{r.body / r.atr:.1f}×", f"≥{p.min_body_atr}×", w_atr),
        _chk("ตัวแท่งเทียบราคาปิด", r.body / r.Close >= p.min_body_pct,
             f"{r.body / r.Close * 100:.1f}%", f"≥{p.min_body_pct*100:.0f}%", w_pct),
        _chk("ปิดใกล้ high ของแท่ง", r.cpos >= p.min_close_pos, f"{r.cpos:.2f}", f"≥{p.min_close_pos}", w_cpos),
    ]


# ------------------------------------------------------------------ ตัวประเมินหลัก
def evaluate(df: pd.DataFrame, symbol: str, market: str, p: Params = P) -> list:
    """ประเมินแท่งล่าสุดของ df คืนรายการสัญญาณ (อาจว่าง) แต่ละตัวมี score / grade / checks"""
    if df is None or len(df) < 130:
        return []
    d = prepare(df)
    return evaluate_at(d, len(d) - 1, symbol, market, p)


def evaluate_at(d: pd.DataFrame, i: int, symbol: str, market: str, p: Params = P) -> list:
    """ประเมินที่แท่งตำแหน่ง i ของ d (ผ่าน prepare แล้ว) ใช้ข้อมูลถึงแท่ง i เท่านั้น (ไม่แอบดูอนาคต)
    ใช้ทั้งการสแกนประจำวัน (i = แท่งล่าสุด) และการรันย้อนหลัง (backtest)"""
    if i < 129:
        return []
    n = i + 1
    last = d.iloc[i]
    if pd.isna(last.vratio) or pd.isna(last.atr) or last.atr <= 0:
        return []
    pos, zone, hi252 = _zone(d, i)
    date = str(d.index[i].date())
    out = []

    def emit(sig, stop, checks, desc, resistance=None, vratio=None, risk=None, extra=None):
        score = _score(checks)
        if score < p.min_score:
            return
        failed = [c["n"] for c in checks if not c["ok"]]
        note = f"{desc} | ผ่าน {len(checks) - len(failed)}/{len(checks)} ข้อ"
        if failed:
            note += " | ไม่ผ่าน: " + ", ".join(failed)
        item = {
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
            "score": score,
            "grade": _grade(score, checks),
            "risk_pct": None if risk is None else round(float(risk) * 100, 1),
            "checks": checks,
            "note": note,
        }
        if extra:
            item.update(extra)
        out.append(item)

    green_today = last.body > 0
    red_today = last.body < 0
    enough = i >= 80

    # ============ Step 1 (แท่งแดง): กดแท่งแดงใหญ่ปลายขาลง วอลุ่มพีค โซนล่าง ============
    if enough and red_today and last.vratio >= p.trigger_vol_ratio and pos < p.gate_zone_max:
        b = -last.body
        c_prev = d.Close.iloc[i - p.down_days]
        low_n = d.Low.iloc[i - p.low_days:i].min()
        chg = last.Close / c_prev - 1
        checks = [
            _chk("แท่งแดงตัวใหญ่ (×ATR)", b >= p.min_body_atr * last.atr, f"{b / last.atr:.1f}×", f"≥{p.min_body_atr}×", 2),
            _chk("ตัวแท่งเทียบราคาปิด", b / last.Close >= p.min_body_pct, f"{b / last.Close * 100:.1f}%", f"≥{p.min_body_pct*100:.0f}%", 1),
            _chk("ปิดอยู่ส่วนล่างของแท่ง (กดลง)", last.cpos <= p.max_red_close_pos, f"{last.cpos:.2f}", f"≤{p.max_red_close_pos}", 1),
            _chk("วอลุ่มพีค (เท่าของเฉลี่ย 20 วัน)", last.vratio >= p.peak_vol_ratio, f"{last.vratio:.1f}×", f"≥{p.peak_vol_ratio}×", 3),
            _chk("โซนล่างของกรอบ 52 สัปดาห์", pos < p.low_zone_max, f"{pos*100:.0f}%", f"<{p.low_zone_max*100:.0f}%", 3),
            _chk(f"ปลายขาลง ({p.down_days} วันลง ≥{p.down_pct*100:.0f}%)", chg <= -p.down_pct, f"{chg*100:+.1f}%", f"≤-{p.down_pct*100:.0f}%", 2),
            _chk(f"ทำ/ใกล้ต่ำสุดใหม่ {p.low_days} วัน", last.Low <= low_n * p.near_low, f"{last.Low / low_n:.2f}×ต่ำสุดเดิม", f"≤{p.near_low}×", 2),
        ]
        emit("CAPITULATION", last.Low, checks,
             "แท่งแดงใหญ่วอลุ่มพีคปลายขาลง รอพักตัววอลุ่มแห้ง (Step 2) ก่อนเข้า | อ้างอิง Stop Loss ใต้ต่ำสุดแท่ง")

    # ============ Step 1 (แท่งเขียว): จุดกลับตัวต้นรอบ ============
    if enough and green_today and last.vratio >= p.trigger_vol_ratio and pos < p.gate_zone_max:
        prior = d.iloc[i - p.dry_prior_days:i]
        base_vol = d.Volume.iloc[max(0, i - 110):i - p.dry_prior_days].mean()
        dry = prior.Volume.mean() / base_vol if base_vol > 0 else 9.0
        prng = (prior.High.max() - prior.Low.min()) / last.Close
        stop = last.Low
        rc, risk = _risk_check(last.Close, stop, p)
        checks = _green_body_checks(last, p) + [
            _chk("วอลุ่มพีค (เท่าของเฉลี่ย 20 วัน)", last.vratio >= p.peak_vol_ratio, f"{last.vratio:.1f}×", f"≥{p.peak_vol_ratio}×", 3),
            _chk("โซนล่างของกรอบ 52 สัปดาห์", pos < p.low_zone_max, f"{pos*100:.0f}%", f"<{p.low_zone_max*100:.0f}%", 3),
            _chk(f"{p.dry_prior_days} วันก่อนหน้าวอลุ่มแห้ง", dry <= p.dry_vol_ratio, f"{dry:.2f}× ของค่าเฉลี่ยยาว", f"≤{p.dry_vol_ratio}×", 2),
            _chk(f"กรอบ {p.dry_prior_days} วันก่อนหน้าแคบ", prng <= p.prior_range_max, f"{prng*100:.1f}%", f"≤{p.prior_range_max*100:.0f}%", 1),
            _chk("ปิดเหนือ high ของฐานพักตัว", last.Close > prior.High.max(), f"{last.Close:.2f} vs {prior.High.max():.2f}", "ปิดสูงกว่า", 1),
            rc,
        ]
        emit("TURN_START", stop, checks,
             "แท่งเขียวใหญ่วอลุ่มพีคที่โซนล่าง หลังพักตัววอลุ่มแห้ง | อ้างอิง Stop Loss ใต้จุดกลับตัว", risk=risk)

    # ============ Step 3: ยกจ่อต้าน / เบรคไฮ ============
    if i >= p.resistance_days + 1 and green_today and last.vratio >= p.trigger_vol_ratio:
        res = d.High.iloc[i - p.resistance_days:i].max()
        ratio = last.Close / res
        if p.gate_res_low <= ratio <= p.gate_res_high:
            base = d.iloc[i - p.base_days:i]
            base_range = (base.High.max() - base.Low.min()) / base.Close.mean()
            broke = last.Close > res
            ath = res >= hi252 * 0.999
            tag = ("เบรคไฮ" if broke else "ยกจ่อแนวต้าน") + (" (ATH)" if ath else "")
            stop = res * 0.98 if broke else last.Low
            rc, risk = _risk_check(last.Close, stop, p)
            checks = _green_body_checks(last, p, w_atr=1, w_pct=0, w_cpos=2)
            checks = [c for c in checks if c["w"] > 0] + [
                _chk("วอลุ่มทะลุ (เท่าของเฉลี่ย 20 วัน)", last.vratio >= p.breakout_vol_ratio, f"{last.vratio:.1f}×", f"≥{p.breakout_vol_ratio}×", 3),
                _chk(f"ปิดจ่อ/ทะลุแนวต้าน {p.resistance_days} วัน",
                     p.near_res_low <= ratio <= p.near_res_high, f"{ratio*100:.0f}% ของแนวต้าน",
                     f"{p.near_res_low*100:.0f}-{p.near_res_high*100:.0f}%", 3),
                _chk(f"กรอบสะสม {p.base_days} วันแคบ", base_range <= p.base_range_max, f"{base_range*100:.0f}%", f"≤{p.base_range_max*100:.0f}%", 2),
            ]
            if i >= p.base_days + 100:
                older = d.Volume.iloc[i - p.base_days - 100:i - p.base_days].mean()
                if older > 0:
                    vr = base.Volume.mean() / older
                    checks.append(_chk("ช่วงสะสมวอลุ่มไม่บวม", vr <= 1.1, f"{vr:.2f}× ของช่วงก่อนหน้า", "≤1.1×", 1))
            checks.append(rc)
            emit("BREAKOUT_PREP", stop, checks,
                 f"{tag} กรอบสะสม {p.base_days} วัน วอลุ่ม {last.vratio:.1f} เท่า | อ้างอิง Stop Loss ใต้แนวต้าน/แท่งสัญญาณ",
                 resistance=res, risk=risk)

    # ============ Step 2: พักตัวจังหวะ 1 หลังแท่งพีค ============
    best = None
    for k in range(p.pause_min_days + 1, p.pause_max_days + 2):
        j = n - k
        if j < 80:
            break
        if d.body.iloc[j] <= 0 or pd.isna(d.vratio.iloc[j]) or d.vratio.iloc[j] < p.trigger_vol_ratio:
            continue
        oj, cj, lj, vj = d.Open.iloc[j], d.Close.iloc[j], d.Low.iloc[j], d.Volume.iloc[j]
        post = d.iloc[j + 1:n]
        if len(post) < p.pause_min_days:
            continue
        pj = _pos_at(d, j)
        if pj >= p.gate_zone_max:
            continue
        prng = (post.High.max() - post.Low.min()) / (cj - oj)
        stop = post.Low.min()
        checks = [
            _chk("แท่งพีคเป็นแท่งเขียวใหญ่", _big_green(d, j, p), f"{d.body.iloc[j] / d.atr.iloc[j]:.1f}×ATR", f"≥{p.min_body_atr}×", 1),
            _chk("วอลุ่มแท่งพีค", d.vratio.iloc[j] >= p.peak_vol_ratio, f"{d.vratio.iloc[j]:.1f}×", f"≥{p.peak_vol_ratio}×", 2),
            _chk("แท่งพีคอยู่โซนล่าง", pj < p.low_zone_max, f"{pj*100:.0f}%", f"<{p.low_zone_max*100:.0f}%", 2),
            _chk("ไม่หลุดต่ำสุดแท่งพีค", post.Low.min() >= lj, f"ต่ำสุดช่วงพัก {post.Low.min():.2f} vs {lj:.2f}", "≥ ต่ำสุดแท่งพีค", 3),
            _chk("ปิดไม่หลุดกลางแท่งพีค", post.Close.min() >= (oj + cj) / 2, f"{post.Close.min():.2f} vs {(oj + cj) / 2:.2f}", "≥ กลางแท่ง", 2),
            _chk("กรอบพักตัวแคบกว่าตัวแท่งพีค", prng <= 1.0, f"{prng:.2f}× ของตัวแท่ง", "≤1.0×", 2),
            _chk("วอลุ่มช่วงพักแห้ง", post.Volume.mean() <= p.pause_vol_ratio * vj, f"{post.Volume.mean() / vj:.2f}× ของแท่งพีค", f"≤{p.pause_vol_ratio}×", 2),
            _chk("2 วันล่าสุดวอลุ่มแห้งสุด", post.Volume.iloc[-2:].mean() <= p.pause_end_vol_ratio * vj,
                 f"{post.Volume.iloc[-2:].mean() / vj:.2f}× ของแท่งพีค", f"≤{p.pause_end_vol_ratio}×", 1),
        ]
        sc = _score(checks)
        if best is None or sc > best[0]:
            best = (sc, j, checks, stop, post)
    if best:
        _, j, checks, stop, post = best
        emit("PAUSE_1", stop, checks,
             f"พักตัว {len(post)} วัน หลังแท่งพีค ({d.index[j].date()}) | อ้างอิง Stop Loss ใต้กรอบพักตัว",
             resistance=d.High.iloc[j:n].max(), vratio=d.vratio.iloc[j],
             risk=(last.Close - stop) / last.Close, extra={"peak_date": str(d.index[j].date())})

    # ============ Step 4: เคลียร์เม่า แล้วยกแท่งเขียวสวน ============
    if enough and green_today and last.vratio >= p.trigger_vol_ratio:
        best = None
        for k in range(p.clear_min_days + 1, p.clear_max_days + 2):
            j = i - k  # แท่งพีคอยู่ก่อนวันนี้ k แท่ง
            if j < 80:
                break
            if d.body.iloc[j] <= 0 or pd.isna(d.vratio.iloc[j]) or d.vratio.iloc[j] < p.trigger_vol_ratio:
                continue
            post = d.iloc[j + 1:i]
            if len(post) < p.clear_min_days:
                continue
            lj, vj = d.Low.iloc[j], d.Volume.iloc[j]
            if post.Close.min() < lj:      # ด่าน: หลุดต่ำสุดแท่งพีคแล้ว ถือว่ารูปพัง
                continue
            if _pos_at(d, j) >= p.gate_zone_max + 0.15:
                continue
            pullback = (d.High.iloc[j] - post.Low.min()) / d.High.iloc[j]
            stop = post.Low.min()
            rc, risk = _risk_check(last.Close, stop, p)
            pv = post.Volume.mean()
            checks = [
                _chk("แท่งพีคก่อนหน้าวอลุ่มพีค", d.vratio.iloc[j] >= p.peak_vol_ratio, f"{d.vratio.iloc[j]:.1f}×", f"≥{p.peak_vol_ratio}×", 2),
                _chk("ไม่หลุดต่ำสุดแท่งพีค", post.Low.min() >= lj, f"{post.Low.min():.2f} vs {lj:.2f}", "≥ ต่ำสุดแท่งพีค", 3),
                _chk("มีการพัก/กดย่อ", pullback >= p.clear_pullback_min, f"{pullback*100:.1f}%", f"≥{p.clear_pullback_min*100:.0f}%", 1),
                _chk("วอลุ่มช่วงเคลียร์แห้ง", pv <= p.pause_vol_ratio * vj, f"{pv / vj:.2f}× ของแท่งพีค", f"≤{p.pause_vol_ratio}×", 2),
                _chk("แท่งเขียววันนี้ตัวใหญ่", last.body >= 1.0 * last.atr, f"{last.body / last.atr:.1f}×ATR", "≥1.0×", 2),
                _chk("ปิดใกล้ high ของแท่ง", last.cpos >= p.min_close_pos, f"{last.cpos:.2f}", f"≥{p.min_close_pos}", 1),
                _chk("วอลุ่มวันนี้ (เท่าของเฉลี่ย 20 วัน)", last.vratio >= p.breakout_vol_ratio, f"{last.vratio:.1f}×", f"≥{p.breakout_vol_ratio}×", 2),
                _chk("วอลุ่มวันนี้เทียบช่วงเคลียร์", last.Volume >= 2 * pv, f"{last.Volume / pv:.1f}×", "≥2×", 2),
                _chk("ปิดเหนือ high ของช่วงเคลียร์", last.Close > post.High.max(), f"{last.Close:.2f} vs {post.High.max():.2f}", "ปิดสูงกว่า", 2),
                _chk("ยังไม่อยู่โซนสูง", pos < 0.66, f"{pos*100:.0f}%", "<66%", 1),
                rc,
            ]
            sc = _score(checks)
            if best is None or sc > best[0]:
                best = (sc, j, checks, stop, risk, len(post))
        if best:
            _, j, checks, stop, risk, npost = best
            emit("CLEAR_SELLERS", stop, checks,
                 f"เคลียร์แรงขาย {npost} วัน หลังแท่งพีค ({d.index[j].date()}) แล้วยกแท่งเขียววอลุ่มเข้า | อ้างอิง Stop Loss ใต้กรอบเคลียร์",
                 vratio=last.vratio, risk=risk, extra={"peak_date": str(d.index[j].date())})

    return out


def liquidity_ok_series(d: pd.DataFrame, info: dict) -> pd.Series:
    """เทียบ passes_liquidity ทุกวัน (ค่าเฉลี่ย 20 วันย้อนหลังถึงวันนั้น)"""
    value = (d.Close * d.Volume).rolling(20).mean()
    return (value >= info["min_value"]) & (d.Close >= info["min_price"])


def passes_liquidity(df: pd.DataFrame, market: str, info: dict) -> bool:
    w = df.iloc[-20:]
    value = float((w.Close * w.Volume).mean())
    return value >= info["min_value"] and float(df.Close.iloc[-1]) >= info["min_price"]

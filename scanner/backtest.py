"""รันกฎย้อนหลังทุกวันในอดีต แล้ววัดผลลัพธ์ข้างหน้า เพื่อใช้เรียนรู้ว่าเกณฑ์ข้อไหนช่วยคัดหุ้นที่ได้กำไรจริง

คำนิยาม "ชนะ" (ปรับได้ที่ค่าคงที่ด้านล่าง)
  เข้าที่ราคาปิดวันสัญญาณ -> นับต่อไปไม่เกิน HORIZON วันทำการ
    ปิดถึง +TARGET ก่อน           = ชนะ (1)
    ปิดต่ำกว่า Stop อ้างอิงก่อน     = แพ้ (0)  (ถ้าเกิดวันเดียวกัน นับว่าแพ้ เพื่อความระมัดระวัง)
    ครบ HORIZON วันโดยไม่ถึงทั้งคู่   = แพ้ (0)  (ไม่ถึงเป้า)
    ข้อมูลยังไม่ถึง HORIZON และยังไม่ถึงทั้งคู่ = ยังไม่รู้ผล ไม่นำมาเรียนรู้ (censored)
"""
import numpy as np
import pandas as pd

from .config import MARKET_INFO, market_of
from .rules import P, evaluate_at, liquidity_ok_series, prepare

TARGET = 0.10      # เป้ากำไร +10% (ราคาปิด)
HORIZON = 60       # วันทำการ
COOLDOWN = 10      # สัญญาณชนิดเดียวกันของหุ้นตัวเดิมภายใน 10 แท่ง นับเฉพาะครั้งแรก (กันตัวอย่างซ้ำซ้อน)
MIN_I = 130


def outcome(close, i, entry, stop, horizon=HORIZON, target=TARGET):
    """คืน (win, days, how)  win = 1/0/None(ยังไม่รู้ผล)"""
    n = len(close)
    end = min(n - 1, i + horizon)
    goal = entry * (1 + target)
    for t in range(i + 1, end + 1):
        c = close[t]
        if stop is not None and c < stop:
            return 0, t - i, "stop"
        if c >= goal:
            return 1, t - i, "target"
    if i + horizon <= n - 1:
        return 0, horizon, "timeout"
    return None, end - i, "open"


def _ret(close, i, k):
    return float(close[i + k] / close[i] - 1) if i + k < len(close) else None


def checks_map(checks):
    return {c["n"]: bool(c["ok"]) for c in checks}


def history_rows(df, symbol, market, p=P):
    """สัญญาณย้อนหลังทุกวันของหุ้น 1 ตัว พร้อมผลลัพธ์"""
    if df is None or len(df) < MIN_I + 5:
        return []
    d = prepare(df)
    close = d.Close.to_numpy()
    liq = liquidity_ok_series(d, MARKET_INFO[market]).to_numpy()
    last_fire = {}
    rows = []
    for i in range(MIN_I, len(d)):
        if not liq[i]:
            continue
        for s in evaluate_at(d, i, symbol, market, p):
            sig = s["signal"]
            prev = last_fire.get(sig)
            last_fire[sig] = i
            if prev is not None and i - prev <= COOLDOWN:
                continue
            win, days, how = outcome(close, i, s["close"], s["stop"])
            if win is None:
                continue
            rows.append({
                "symbol": symbol, "market": market, "signal": sig, "date": s["date"],
                "score": s["score"], "grade": s["grade"], "risk_pct": s["risk_pct"],
                "checks": checks_map(s["checks"]),
                "win": win, "days": days, "how": how,
                "ret20": _ret(close, i, 20), "ret60": _ret(close, i, 60), "src": "backtest",
            })
    return rows


def build_dataset(price_data: dict, p=P, log=print):
    rows = []
    for k, (t, df) in enumerate(price_data.items(), 1):
        rows += history_rows(df, t, market_of(t), p)
        if k % 100 == 0:
            log(f"  backtest {k}/{len(price_data)} หุ้น | ตัวอย่างสะสม {len(rows)}")
    return rows


def live_rows(state: dict):
    """ผลของหุ้นที่ระบบติดตามจริง (tracking.json) ที่รู้ผลแล้ว นำมาเป็นข้อมูลเรียนรู้เพิ่ม"""
    rows = []
    for it in state.get("items", []):
        h = it.get("history") or []
        if len(h) < 2 or not it.get("checks") or not it.get("signals"):
            continue
        close = np.array([c for _, c in h], float)
        win, days, how = outcome(close, 0, it["entry_price"], it.get("stop"))
        if win is None:
            continue
        rows.append({
            "symbol": it["symbol"], "market": it["market"], "signal": it["signals"][0]["signal"],
            "date": it["first_date"], "score": it.get("score"), "grade": it.get("grade"),
            "risk_pct": it.get("risk_pct"), "checks": checks_map(it["checks"]),
            "win": win, "days": days, "how": how,
            "ret20": _ret(close, 0, 20), "ret60": _ret(close, 0, 60), "src": "live",
        })
    return rows

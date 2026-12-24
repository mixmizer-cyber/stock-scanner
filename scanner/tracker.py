"""ติดตามหุ้นที่ผ่านเงื่อนไข 90 วัน นับจากวันแรกที่เข้าเงื่อนไข"""
import json
from datetime import date, timedelta
from pathlib import Path

from .config import TRACK_DAYS

EMPTY = {"updated": None, "items": []}


def load_state(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"updated": None, "items": []}


def save_state(state: dict, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _find_active(state, symbol):
    for it in state["items"]:
        if it["symbol"] == symbol and it["status"] == "active":
            return it
    return None


def add_signals(state: dict, signals: list) -> list:
    """เพิ่มสัญญาณเข้าระบบติดตาม คืนเฉพาะสัญญาณ "ใหม่จริง" (ยังไม่เคยบันทึก)"""
    new = []
    for s in signals:
        it = _find_active(state, s["symbol"])
        key = {"date": s["date"], "signal": s["signal"]}
        if it is None:
            first = date.fromisoformat(s["date"])
            it = {
                "id": f'{s["symbol"]}_{s["date"]}',
                "symbol": s["symbol"],
                "market": s["market"],
                "first_date": s["date"],
                "entry_price": s["close"],
                "expire_date": str(first + timedelta(days=TRACK_DAYS)),
                "status": "active",
                "signals": [],
                "stop": s["stop"],
                "zone": s["zone"],
                "score": s.get("score"),
                "grade": s.get("grade"),
                "risk_pct": s.get("risk_pct"),
                "p_win": s.get("p_win"),
                "checks": s.get("checks", []),
                "history": [],
            }
            state["items"].append(it)
        if key not in [{"date": x["date"], "signal": x["signal"]} for x in it["signals"]]:
            it["signals"].append({**key, "close": s["close"], "note": s["note"],
                                  "score": s.get("score"), "grade": s.get("grade")})
            if (s.get("score") or 0) > (it.get("best_score") or 0):
                it["best_score"] = s.get("score")
            new.append(s)
    return new


def _stats(it):
    closes = [c for _, c in it["history"]]
    if not closes:
        return
    entry = it["entry_price"]
    it["last_date"], it["last_price"] = it["history"][-1]
    it["pct"] = round((closes[-1] / entry - 1) * 100, 2)
    it["max_pct"] = round((max(closes) / entry - 1) * 100, 2)
    it["min_pct"] = round((min(closes) / entry - 1) * 100, 2)
    it["days"] = (date.fromisoformat(it["last_date"]) - date.fromisoformat(it["first_date"])).days
    it["hit_stop"] = bool(it.get("stop") and min(closes) < it["stop"])


def update_prices(state: dict, price_data: dict, as_of: date):
    """คำนวณประวัติราคา/ % เปลี่ยนแปลงใหม่ทุกครั้ง (รันซ้ำได้ผลเดิม) และปิดรายการที่ครบ 90 วัน"""
    for it in state["items"]:
        if it["status"] != "active":
            continue
        df = price_data.get(it["symbol"])
        if df is not None and len(df):
            first = it["first_date"]
            end = min(as_of, date.fromisoformat(it["expire_date"]))
            sub = df.loc[(df.index >= first) & (df.index <= str(end))]
            if len(sub):
                it["history"] = [[str(i.date()), round(float(c), 4)] for i, c in sub.Close.items()]
        _stats(it)
        if as_of > date.fromisoformat(it["expire_date"]):
            it["status"] = "closed"
    state["updated"] = str(as_of)


def prune(state: dict, keep_days: int = 400):
    cutoff = date.today() - timedelta(days=keep_days)
    state["items"] = [i for i in state["items"]
                      if i["status"] == "active" or date.fromisoformat(i["first_date"]) >= cutoff]


def active_symbols(state):
    return [i["symbol"] for i in state["items"] if i["status"] == "active"]

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scanner import demo, tracker
from scanner.rules import evaluate


def sigs(df, sym="X.BK"):
    return {s["signal"] for s in evaluate(df, sym, "TH")}


def test_flat_has_no_signal():
    for seed in range(1, 6):
        assert sigs(demo.flat(seed)) == set()


def test_turn_start():
    assert "TURN_START" in sigs(demo.turn_start())


def test_breakout_prep():
    assert "BREAKOUT_PREP" in sigs(demo.breakout_prep())


def test_pause_1():
    s = sigs(demo.pause_1())
    assert "PAUSE_1" in s and "TURN_START" not in s


def test_too_short_history():
    assert evaluate(demo.flat().iloc[-50:], "X.BK", "TH") == []


def test_tracker_flow():
    df = demo.turn_start()
    s = evaluate(df, "A.BK", "TH")
    st = {"updated": None, "items": []}
    assert len(tracker.add_signals(st, s)) == len(s)
    assert tracker.add_signals(st, s) == []  # รันซ้ำไม่ซ้ำซ้อน
    assert len(st["items"]) == 1
    # ราคาวันถัดไปขึ้น 10%
    nxt = df.copy()
    row = nxt.iloc[-1].copy()
    nxt.loc[nxt.index[-1] + __import__("pandas").Timedelta(days=3)] = row * 1.10
    tracker.update_prices(st, {"A.BK": nxt}, date(2026, 12, 25))
    it = st["items"][0]
    assert it["status"] == "active"
    assert abs(it["pct"] - 10.0) < 0.5 and it["max_pct"] >= it["pct"] - 1e-9
    # ครบ 90 วัน ปิดรายการ และไม่เขียนทับสถิติด้วยราคาหลังหมดอายุ
    tracker.update_prices(st, {"A.BK": nxt}, date(2027, 4, 1))
    assert st["items"][0]["status"] == "closed"
    # สัญญาณใหม่หลังปิดรายการ ต้องเปิดรายการใหม่
    s2 = [dict(x, date="2027-04-02") for x in s]
    tracker.add_signals(st, s2)
    assert len(st["items"]) == 2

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


def test_capitulation():
    r = [x for x in evaluate(demo.capitulation(), "X.BK", "TH") if x["signal"] == "CAPITULATION"]
    assert r and r[0]["grade"] == "A" and r[0]["score"] == 100


def test_clear_sellers():
    assert "CLEAR_SELLERS" in sigs(demo.clear_sellers())


def test_partial_match_graded_c():
    """วอลุ่มไม่ถึงเกณฑ์เต็ม: ยังต้องแสดง แต่เกรดต่ำลงและระบุข้อที่ไม่ผ่าน"""
    r = [x for x in evaluate(demo.turn_start(21, last_vol=1.0e6), "X.BK", "TH") if x["signal"] == "TURN_START"]
    assert r, "ต้องแสดงเมื่อคะแนน >= 70"
    x = r[0]
    assert x["grade"] == "C" and 70 <= x["score"] < 85
    failed = [c["n"] for c in x["checks"] if not c["ok"]]
    assert any("วอลุ่มพีค" in n for n in failed)
    assert "ไม่ผ่าน:" in x["note"]


def test_full_match_is_grade_a():
    x = [y for y in evaluate(demo.turn_start(), "X.BK", "TH") if y["signal"] == "TURN_START"][0]
    assert x["score"] == 100 and x["grade"] == "A" and all(c["ok"] for c in x["checks"])


def test_below_min_score_hidden():
    from scanner.rules import Params
    strict = Params(min_score=101)
    assert evaluate(demo.turn_start(), "X.BK", "TH", strict) == []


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

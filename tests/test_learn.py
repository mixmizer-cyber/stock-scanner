import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scanner import backtest, demo, learn
from scanner.rules import evaluate, evaluate_at, prepare


def test_outcome_rules():
    flat = [100.0] * 5
    up = flat + [104, 108, 110.5] + [111] * 10
    assert backtest.outcome(np.array(up), 4, 100, 90)[0] == 1
    dn = flat + [97, 92, 89] + [111] * 10          # หลุด Stop ก่อน
    assert backtest.outcome(np.array(dn), 4, 100, 90)[:1] == (0,) and backtest.outcome(np.array(dn), 4, 100, 90)[2] == "stop"
    sideways = np.array([100.0] * 80)
    assert backtest.outcome(sideways, 4, 100, 90)[2] == "timeout"
    short = np.array([100.0] * 30)
    assert backtest.outcome(short, 4, 100, 90)[0] is None  # ยังไม่รู้ผล ไม่นำมาเรียนรู้
    # วันเดียวกันที่ทั้งหลุด Stop และถึงเป้า ไม่เกิดขึ้นกับราคาปิดวันเดียว แต่ถ้าปิดหลุดก่อน ต้องนับแพ้
    assert backtest.outcome(np.array([100, 89, 120.0] + [120] * 70), 0, 100, 90)[0] == 0


def test_no_lookahead():
    """ผลที่ตำแหน่ง i ของข้อมูลเต็ม ต้องเท่ากับผลของข้อมูลที่ตัดไว้แค่ถึง i"""
    import json
    for df in (demo.pause_1(), demo.clear_sellers(), demo.turn_start()):
        d = prepare(df)
        for cut in range(len(df) - 10, len(df) + 1):
            a = evaluate(df.iloc[:cut], "X", "TH")
            b = evaluate_at(d, cut - 1, "X", "TH")
            assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def _synthetic(n=1400, seed=0, signal=True):
    rng = np.random.default_rng(seed)
    rows = []
    d0 = date(2022, 1, 1)
    for k in range(n):
        ck = {f"c{j}": bool(rng.random() < 0.5) for j in range(4)}
        z = -1.0 + (1.6 * ck["c0"] + 0.8 * ck["c1"] if signal else 0.0)
        win = int(rng.random() < 1 / (1 + np.exp(-z)))
        rows.append({"symbol": f"S{k}", "market": "TH", "signal": "TURN_START",
                     "date": str(d0 + timedelta(days=k // 3)), "score": int(50 + 20 * sum(ck.values())),
                     "grade": "C", "risk_pct": 5.0, "checks": ck, "win": win, "days": 10, "how": "x",
                     "ret20": 0.0, "ret60": 0.0, "src": "backtest"})
    return rows


def test_learner_recovers_real_effect():
    res = learn.learn_signal(_synthetic(signal=True))
    assert res["valid"], res["validation"]
    m = res["model"]
    w = dict(zip(m["features"], m["w"]))
    assert w["c0"] > w["c1"] > 0.3 and abs(w["c2"]) < 0.35 and abs(w["c3"]) < 0.35
    assert res["validation"]["auc_test"] > 0.6


def test_learner_rejects_noise():
    valid = sum(learn.learn_signal(_synthetic(signal=False, seed=s))["valid"] for s in range(20))
    assert valid <= 4, f"ปฏิเสธสัญญาณรบกวนได้ไม่พอ ({valid}/20 ผ่าน)"


def test_not_enough_samples():
    res = learn.learn_signal(_synthetic(n=120))
    assert not res["valid"] and "ตัวอย่างไม่พอ" in res["validation"]["reason"]


def test_apply_learned_and_hash_guard():
    res = learn.learn(_synthetic(signal=True))
    sig = {"signal": "TURN_START", "checks": [{"n": "c0", "ok": True}, {"n": "c1", "ok": True},
                                                {"n": "c2", "ok": False}, {"n": "c3", "ok": False}]}
    sig_bad = {"signal": "TURN_START", "checks": [{"n": "c0", "ok": False}, {"n": "c1", "ok": False},
                                                    {"n": "c2", "ok": True}, {"n": "c3", "ok": True}]}
    assert learn.apply_learned([sig, sig_bad], res) == 2
    assert sig["p_win"] > sig_bad["p_win"] + 20
    res["params_hash"] = "stale"
    s2 = {"signal": "TURN_START", "checks": sig["checks"]}
    assert learn.apply_learned([s2], res) == 0 and "p_win" not in s2  # พารามิเตอร์เปลี่ยน -> ไม่ใช้โมเดลเก่า


def test_history_rows_run_on_demo():
    rows = backtest.history_rows(demo.flat(), "X.BK", "TH")
    assert rows == []  # ข้อมูลนิ่งไม่ควรมีสัญญาณ
    df = demo.turn_start()
    rows = backtest.history_rows(df, "X.BK", "TH")
    assert all(r["win"] in (0, 1) and "checks" in r for r in rows)

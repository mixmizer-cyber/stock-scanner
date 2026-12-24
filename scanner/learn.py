"""เรียนรู้จากผลการคัดจริง: เกณฑ์ข้อไหนช่วยแยกหุ้นที่ "ชนะ" ออกจากที่ไม่ชนะ แล้วนำไปประเมินสัญญาณใหม่

ขั้นตอน
  1) รับชุดข้อมูล (สัญญาณ + ค่าผ่าน/ไม่ผ่านของทุกเกณฑ์ + ผลลัพธ์) จาก backtest และจากหุ้นที่ติดตามจริง
  2) ต่อสัญญาณ: สถิติรายเกณฑ์ (อัตราชนะเมื่อผ่าน vs ไม่ผ่าน), อัตราชนะแยกตามเกรด
  3) โมเดล logistic regression (L2) บนค่าผ่าน/ไม่ผ่านของเกณฑ์ -> ความน่าจะเป็นที่จะชนะ
  4) ตรวจสอบนอกตัวอย่าง: เทรนช่วงเวลาแรก 70% ทดสอบช่วงหลัง 30% (ตามลำดับเวลา ไม่สุ่มปน)
     โมเดลถูกนำไปใช้จริงก็ต่อเมื่อผ่านเกณฑ์ตรวจสอบเท่านั้น ไม่งั้นระบบใช้คะแนนจากเกณฑ์เดิม
"""
import argparse
import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .backtest import HORIZON, TARGET, build_dataset, live_rows
from .config import DEFAULT_MARKETS, ROOT, WEB_DATA_DIR
from .rules import P, SIGNAL_LABELS

LEARNED_PATH = ROOT / "data" / "learned.json"
TRAIN_FRAC = 0.7
MIN_TRAIN, MIN_TEST = 150, 50
MIN_AUC = 0.55
L2 = 2.0


def params_hash(p=P) -> str:
    return hashlib.sha1(json.dumps(asdict(p), sort_keys=True).encode()).hexdigest()[:10]


# ---------------------------------------------------------------- คณิตศาสตร์ (numpy ล้วน)
def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def fit_logistic(X, y, l2=L2, iters=60):
    """Newton-Raphson + L2 (ไม่ลงโทษ intercept)  คืน (w, b)"""
    n, k = X.shape
    A = np.hstack([np.ones((n, 1)), X])
    beta = np.zeros(k + 1)
    reg = np.eye(k + 1) * l2
    reg[0, 0] = 0.0
    for _ in range(iters):
        pr = _sigmoid(A @ beta)
        g = A.T @ (pr - y) + reg @ beta
        H = (A * (pr * (1 - pr))[:, None]).T @ A + reg + np.eye(k + 1) * 1e-9
        step = np.linalg.solve(H, g)
        beta -= step
        if np.max(np.abs(step)) < 1e-7:
            break
    return beta[1:], float(beta[0])


def predict(X, w, b):
    return _sigmoid(X @ np.asarray(w) + b)


def auc(y, s):
    """พื้นที่ใต้กราฟ ROC แบบจัดอันดับ (จัดการค่าเสมอกันด้วยอันดับเฉลี่ย)"""
    y = np.asarray(y)
    s = np.asarray(s, float)
    pos, neg = int(y.sum()), int(len(y) - y.sum())
    if pos == 0 or neg == 0:
        return None
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s))
    ss = s[order]
    i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and ss[j + 1] == ss[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def _wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return float(max(0, c - h)), float(min(1, c + h))


# ---------------------------------------------------------------- เรียนรู้ต่อสัญญาณ
def _avg(rows, key):
    v = [r[key] for r in rows if r.get(key) is not None]
    return float(np.mean(v)) if v else None


def _summ(rows):
    n = len(rows)
    w = sum(r["win"] for r in rows)
    lo, hi = _wilson(w, n)
    return {"n": n, "win": round(w / n, 4) if n else None, "win_lo": lo, "win_hi": hi,
            "avg_ret20": _avg(rows, "ret20"), "avg_ret60": _avg(rows, "ret60")}


def learn_signal(rows):
    rows = sorted(rows, key=lambda r: r["date"])
    n = len(rows)
    out = {"n": n, "overall": _summ(rows), "by_grade": {}, "checks": [], "model": None, "valid": False,
           "validation": None}
    for g in "ABC":
        gr = [r for r in rows if r.get("grade") == g]
        if gr:
            out["by_grade"][g] = _summ(gr)

    # สถิติรายเกณฑ์
    names = sorted({k for r in rows for k in r["checks"]})
    for nm in names:
        have = [r for r in rows if nm in r["checks"]]
        ps = [r for r in have if r["checks"][nm]]
        fs = [r for r in have if not r["checks"][nm]]
        item = {"n": nm, "n_pass": len(ps), "n_fail": len(fs),
                "win_pass": round(sum(r["win"] for r in ps) / len(ps), 4) if ps else None,
                "win_fail": round(sum(r["win"] for r in fs) / len(fs), 4) if fs else None, "z": None}
        if len(ps) >= 10 and len(fs) >= 10:
            p1, p2 = item["win_pass"], item["win_fail"]
            pp = (sum(r["win"] for r in have)) / len(have)
            se = np.sqrt(pp * (1 - pp) * (1 / len(ps) + 1 / len(fs))) if 0 < pp < 1 else None
            item["z"] = round(float((p1 - p2) / se), 2) if se else None
        out["checks"].append(item)

    # ฟีเจอร์ที่ใช้ในโมเดล: เกณฑ์ที่มีในเกือบทุกแถว และไม่ผ่าน/ผ่านครบเกือบทุกแถวไม่ได้
    feat = []
    for nm in names:
        have = sum(1 for r in rows if nm in r["checks"])
        if have < 0.95 * n:
            continue
        pr = sum(1 for r in rows if r["checks"].get(nm)) / n
        if 0.03 <= pr <= 0.97:
            feat.append(nm)
    out["features"] = feat
    if n < MIN_TRAIN + MIN_TEST or not feat:
        out["validation"] = {"reason": f"ตัวอย่างไม่พอ (มี {n} ต้องการอย่างน้อย {MIN_TRAIN + MIN_TEST})" if n < MIN_TRAIN + MIN_TEST
                             else "เกณฑ์ไม่มีความแปรผันพอให้เรียนรู้"}
        return out

    X = np.array([[1.0 if r["checks"].get(nm) else 0.0 for nm in feat] for r in rows])
    y = np.array([r["win"] for r in rows], float)
    cut = int(n * TRAIN_FRAC)
    # ตัดที่ขอบวันที่ให้สะอาด (ไม่ให้วันเดียวกันคร่อมทั้งสองฝั่ง)
    while 0 < cut < n and rows[cut]["date"] == rows[cut - 1]["date"]:
        cut += 1
    Xtr, ytr, Xte, yte = X[:cut], y[:cut], X[cut:], y[cut:]
    sc_te = np.array([r.get("score") or 0 for r in rows[cut:]], float)
    val = {"n_train": int(len(ytr)), "n_test": int(len(yte)), "split_date": rows[cut]["date"] if cut < n else None,
           "base_win_test": float(yte.mean()) if len(yte) else None}
    if len(ytr) >= MIN_TRAIN and len(yte) >= MIN_TEST and 0 < ytr.sum() < len(ytr):
        w, b = fit_logistic(Xtr, ytr)
        pte = predict(Xte, w, b)
        val["auc_test"] = auc(yte, pte)
        val["auc_manual_test"] = auc(yte, sc_te)
        q = np.quantile(pte, 0.75)
        top = yte[pte >= q]
        val["top_quartile_win"] = float(top.mean()) if len(top) else None
        val["top_quartile_n"] = int(len(top))
        ok = (val["auc_test"] is not None and val["auc_test"] >= MIN_AUC
              and val["top_quartile_win"] is not None and val["top_quartile_win"] > val["base_win_test"])
        val["reason"] = "ผ่านการตรวจสอบนอกตัวอย่าง" if ok else "ไม่ผ่านการตรวจสอบนอกตัวอย่าง (ยังไม่ดีกว่าการเดา) จึงไม่นำไปใช้"
        out["valid"] = bool(ok)
        # เทรนใหม่ด้วยข้อมูลทั้งหมดสำหรับใช้งานจริง
        wf, bf = fit_logistic(X, y)
        out["model"] = {"features": feat, "w": [round(float(v), 4) for v in wf], "b": round(bf, 4)}
    else:
        val["reason"] = "ตัวอย่างฝั่งเทรน/ทดสอบไม่พอหรือผลลัพธ์ไม่หลากหลาย"
    out["validation"] = val
    return out


def learn(rows, p=P):
    by = {}
    for r in rows:
        by.setdefault(r["signal"], []).append(r)
    dates = sorted(r["date"] for r in rows) if rows else []
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "params_hash": params_hash(p),
        "definition": {"target_pct": TARGET * 100, "horizon_days": HORIZON,
                       "text": f"ชนะ = ราคาปิดถึง +{TARGET*100:.0f}% ภายใน {HORIZON} วันทำการ ก่อนปิดหลุด Stop อ้างอิง"},
        "n_rows": len(rows), "n_live": sum(1 for r in rows if r.get("src") == "live"),
        "date_from": dates[0] if dates else None, "date_to": dates[-1] if dates else None,
        "signals": {sig: learn_signal(rs) for sig, rs in by.items()},
        "labels": SIGNAL_LABELS,
    }


# ---------------------------------------------------------------- ใช้โมเดลกับสัญญาณใหม่
def load_learned(path=LEARNED_PATH):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def apply_learned(signals, learned, p=P):
    """ใส่ p_win (%) ให้สัญญาณ ถ้าโมเดลของสัญญาณนั้นผ่านการตรวจสอบ และพารามิเตอร์กฎตรงกับตอนเรียนรู้"""
    if not learned or learned.get("params_hash") != params_hash(p):
        return 0
    k = 0
    for s in signals:
        m = (learned.get("signals", {}).get(s["signal"]) or {})
        if not m.get("valid") or not m.get("model"):
            continue
        ok = {c["n"]: c["ok"] for c in s["checks"]}
        feat = m["model"]["features"]
        x = np.array([1.0 if ok.get(nm) else 0.0 for nm in feat])
        s["p_win"] = round(float(predict(x, m["model"]["w"], m["model"]["b"])) * 100, 1)
        s["p_base"] = round(float(m["overall"]["win"]) * 100, 1)
        s["learn_n"] = m["n"]
        k += 1
    return k


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description="รัน backtest + เรียนรู้ แล้วเขียน data/learned.json และ docs/data/learning.json")
    ap.add_argument("--markets", nargs="+", default=DEFAULT_MARKETS)
    ap.add_argument("--years", type=int, default=4, help="จำนวนปีราคาย้อนหลังที่ดึงมา backtest")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--out-dir", default=str(WEB_DATA_DIR))
    ap.add_argument("--learned-path", default=str(LEARNED_PATH))
    a = ap.parse_args(argv)

    if a.demo:
        from .demo import demo_prices
        price_data = demo_prices()
    else:
        from .data import download_prices
        from .universe import load_universe
        uni = load_universe(a.markets, refresh=True)
        tickers = [t for ts in uni.values() for t in ts]
        print(f"ดึงราคา {len(tickers)} รายการ ย้อนหลัง {a.years} ปี ...")
        price_data = download_prices(tickers, period=f"{a.years}y")
    print(f"backtest {len(price_data)} หุ้น ...")
    rows = build_dataset(price_data)
    from . import tracker
    rows += live_rows(tracker.load_state(Path(a.out_dir) / "tracking.json"))
    # กันซ้ำระหว่าง backtest กับ live (หุ้น/วัน/สัญญาณเดียวกัน ให้ใช้ live)
    seen, merged = {}, []
    for r in rows:
        k = (r["symbol"], r["date"], r["signal"])
        if k in seen and r["src"] == "backtest":
            continue
        seen[k] = len(merged)
        merged.append(r)
    res = learn(merged)
    Path(a.learned_path).parent.mkdir(parents=True, exist_ok=True)
    Path(a.learned_path).write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    Path(a.out_dir).mkdir(parents=True, exist_ok=True)
    (Path(a.out_dir) / "learning.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"ตัวอย่างทั้งหมด {res['n_rows']} (จากติดตามจริง {res['n_live']})")
    for sig, m in res["signals"].items():
        v = m.get("validation") or {}
        print(f"  {sig:<14} n={m['n']:<5} ชนะ {((m['overall']['win'] or 0)*100):.0f}% | "
              f"โมเดล: {'ใช้ได้' if m['valid'] else 'ยังไม่ใช้'} ({v.get('reason', '')})")


if __name__ == "__main__":
    main()

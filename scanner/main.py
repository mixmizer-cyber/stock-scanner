"""จุดเริ่มรัน: python -m scanner.main [--markets TH US ...] [--dry-run] [--demo]"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import tracker
from .config import DEFAULT_MARKETS, MARKET_INFO, MIN_BARS, WEB_DATA_DIR, market_of
from .emailer import build_email, send_email
from .learn import apply_learned, load_learned
from .rules import evaluate, passes_liquidity
from .universe import load_universe


def pages_url():
    if os.environ.get("PAGES_URL"):
        return os.environ["PAGES_URL"]
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner}.github.io/{name}/"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--markets", nargs="+", default=DEFAULT_MARKETS, choices=list(MARKET_INFO))
    ap.add_argument("--demo", action="store_true", help="ใช้ข้อมูลจำลอง ไม่ต่อเน็ต")
    ap.add_argument("--dry-run", action="store_true", help="ไม่ส่งอีเมล เขียนไฟล์ตัวอย่างไว้ที่ out/")
    ap.add_argument("--no-refresh", action="store_true", help="ไม่ดึงรายชื่อ S&P500 ใหม่")
    ap.add_argument("--out-dir", default=str(WEB_DATA_DIR))
    a = ap.parse_args(argv)

    out_dir = Path(a.out_dir)
    run_date = datetime.now(ZoneInfo("Asia/Bangkok")).date()
    print(f"== สแกนวันที่ {run_date} ตลาด: {', '.join(a.markets)} ==")

    if a.demo:
        from .demo import demo_prices
        price_data = demo_prices()
        universe = {m: [t for t in price_data if market_of(t) == m] for m in a.markets}
    else:
        from .data import download_prices
        universe = load_universe(a.markets, refresh=not a.no_refresh)
        all_t = [t for ts in universe.values() for t in ts]
        print(f"ดึงราคา {len(all_t)} รายการ ...")
        price_data = download_prices(all_t)

    signals, scanned, missing = [], {}, []
    for m, tickers in universe.items():
        info = MARKET_INFO[m]
        ok = 0
        for t in tickers:
            df = price_data.get(t)
            if df is None or len(df) < MIN_BARS:
                missing.append(t)
                continue
            if (run_date - df.index[-1].date()).days > 7:  # ข้อมูลเก่าเกิน (หยุดซื้อขาย/ถอนจดทะเบียน)
                missing.append(t)
                continue
            ok += 1
            if not passes_liquidity(df, m, info):
                continue
            signals += evaluate(df, t, m)
        scanned[m] = ok
        print(f"  {m}: สแกนได้ {ok}/{len(tickers)} | สัญญาณสะสม {sum(1 for s in signals if s['market']==m)}")

    learned = load_learned()
    k = apply_learned(signals, learned)
    if k:
        print(f"ใส่ความน่าจะเป็นที่เรียนรู้ได้ให้ {k} สัญญาณ")
    elif learned:
        print("มีผลเรียนรู้ แต่ยังไม่มีโมเดลที่ผ่านการตรวจสอบ หรือพารามิเตอร์กฎเปลี่ยนไป — ใช้คะแนนจากเกณฑ์ตามเดิม")
    signals.sort(key=lambda x: (-x["score"], x["market"], x["symbol"]))
    track_path = out_dir / "tracking.json"
    state = tracker.load_state(track_path)
    new = tracker.add_signals(state, signals)
    new_keys = {(s["symbol"], s["signal"], s["date"]) for s in new}

    need = [s for s in tracker.active_symbols(state) if s not in price_data]
    if need and not a.demo:
        from .data import download_prices
        price_data.update(download_prices(need))
    tracker.update_prices(state, price_data, run_date)
    tracker.prune(state)
    tracker.save_state(state, track_path)

    for s in signals:
        s["new"] = (s["symbol"], s["signal"], s["date"]) in new_keys
    latest = {"run_date": str(run_date), "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "signals": signals, "scanned": scanned, "missing": missing}
    (out_dir / "latest.json").write_text(json.dumps(latest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    grades = {g: sum(1 for x in signals if x["grade"] == g) for g in "ABC"}
    print(f"สัญญาณทั้งหมด {len(signals)} (เกรด A {grades['A']} / B {grades['B']} / C {grades['C']}) "
          f"| ใหม่ {len(new)} | ติดตามอยู่ {len(tracker.active_symbols(state))}")

    subject, html_body, text_body = build_email(str(run_date), new, state, pages_url(), len(missing))
    user, pw = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    to = [x.strip() for x in os.environ.get("MAIL_TO", user or "").split(",") if x.strip()]
    if a.dry_run or not (user and pw and to):
        outp = Path("out")
        outp.mkdir(exist_ok=True)
        (outp / "email.html").write_text(html_body, encoding="utf-8")
        print(f"ไม่ได้ส่งอีเมล ({'dry-run' if a.dry_run else 'ยังไม่ตั้ง GMAIL_USER/GMAIL_APP_PASSWORD'}) — ตัวอย่างอยู่ที่ out/email.html")
    else:
        send_email(subject, html_body, text_body, user, pw, to)
        print(f"ส่งอีเมลถึง {', '.join(to)} แล้ว")


if __name__ == "__main__":
    main()

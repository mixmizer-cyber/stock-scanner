"""สร้างและส่งอีเมลสรุปสัญญาณประจำเช้า (Gmail SMTP + App Password)"""
import html
import smtplib
from email.message import EmailMessage

from .config import MARKET_INFO
from .rules import SIGNAL_LABELS

FLAG = {"US": "🇺🇸", "TH": "🇹🇭", "HK": "🇭🇰", "JP": "🇯🇵", "KR": "🇰🇷", "SG": "🇸🇬"}
DISCLAIMER = ("ข้อมูลนี้เป็นผลสแกนตามกฎเชิงเทคนิคเพื่อการศึกษา ไม่ใช่คำแนะนำซื้อขาย "
              "ข้อมูลราคาจาก Yahoo Finance อาจล่าช้า/คลาดเคลื่อน ตรวจกราฟจริงและบริหารความเสี่ยงด้วยตนเองทุกครั้ง")


def _e(x):
    return html.escape(str(x))


def _link(sym):
    return f'<a href="https://finance.yahoo.com/quote/{_e(sym)}" style="color:#0a58ca;text-decoration:none">{_e(sym)}</a>'


def build_email(run_date, new_signals, tracking, pages_url=None, missing=0):
    n = len(new_signals)
    subject = f"[สแกนหุ้น] {run_date} พบสัญญาณใหม่ {n} ตัว" if n else f"[สแกนหุ้น] {run_date} ไม่พบสัญญาณใหม่"

    css_th = "padding:6px 8px;text-align:left;background:#f1f3f5;border-bottom:1px solid #dee2e6;font-size:13px"
    css_td = "padding:6px 8px;border-bottom:1px solid #eee;font-size:13px"
    parts = [f'<div style="font-family:Tahoma,Arial,sans-serif;max-width:860px;color:#212529">',
             f'<h2 style="margin:0 0 4px">สแกนหุ้น TF D ประจำวันที่ {_e(run_date)}</h2>',
             f'<div style="color:#6c757d;font-size:13px;margin-bottom:12px">พบสัญญาณใหม่ {n} ตัว | กำลังติดตาม {sum(1 for i in tracking["items"] if i["status"]=="active")} ตัว</div>']
    text = [f"สแกนหุ้น TF D {run_date} — สัญญาณใหม่ {n} ตัว", ""]

    GC = {"A": "#12805c", "B": "#d68a00", "C": "#8a94a6"}
    TOP = 20
    for sig, label in SIGNAL_LABELS.items():
        rows = [s for s in new_signals if s["signal"] == sig]
        if not rows:
            continue
        rows.sort(key=lambda r: (-r.get("score", 0), r["market"], -r["vol_ratio"]))
        shown = rows[:TOP]
        parts.append(f'<h3 style="margin:18px 0 6px">{_e(label)} ({len(rows)})</h3>')
        parts.append('<table style="border-collapse:collapse;width:100%"><tr>' + "".join(
            f'<th style="{css_th}">{h}</th>' for h in ["หุ้น", "ตลาด", "คะแนน", "ราคาปิด", "วอลุ่ม(เท่า)", "โซน", "Stop อ้างอิง (ห่าง)"]) + "</tr>")
        text.append(f"== {label} ({len(rows)}) ==")
        for s in shown:
            cur = MARKET_INFO[s["market"]]["currency"]
            g = s.get("grade", "C")
            badge = (f'<span style="background:{GC.get(g, "#8a94a6")};color:#fff;border-radius:4px;padding:1px 7px;font-weight:bold">'
                     f'{s.get("score", 0)} ({g})</span>')
            risk = f' ({s["risk_pct"]}%)' if s.get("risk_pct") is not None else ""
            parts.append("<tr>" + "".join(f'<td style="{css_td}">{c}</td>' for c in [
                f"<b>{_link(s['symbol'])}</b>", f'{FLAG.get(s["market"], "")} {s["market"]}', badge,
                f'{s["close"]:,.2f} {cur}', f'{s["vol_ratio"]:.1f}x', _e(s["zone"]),
                f'{s["stop"]:,.2f}{risk}']) + "</tr>")
            failed = [c for c in s.get("checks", []) if not c["ok"]]
            if failed:
                msg = "ไม่ผ่าน: " + "; ".join(f'{c["n"]} (ได้ {c["v"]}, ต้อง {c["need"]})' for c in failed)
            else:
                msg = "ผ่านครบทุกเกณฑ์"
            if s.get("p_win") is not None:
                msg += (f" | เรียนรู้จากผลจริง: โอกาสชนะ {s['p_win']:.0f}% "
                        f"(เฉลี่ยของสัญญาณนี้ {s['p_base']:.0f}%, n={s['learn_n']})")
            parts.append(f'<tr><td colspan="7" style="padding:0 8px 6px;border-bottom:1px solid #eee;font-size:12px;color:#6c757d">{_e(msg)}</td></tr>')
            text.append(f'{s["symbol"]:<12} {s["market"]} คะแนน {s.get("score", 0)}({g}) ปิด {s["close"]:,.2f} วอลุ่ม {s["vol_ratio"]:.1f}x '
                        f'โซน{s["zone"]} Stop {s["stop"]:,.2f}{risk} | {msg}')
        if len(rows) > TOP:
            parts.append(f'<tr><td colspan="7" style="padding:6px 8px;font-size:12px;color:#6c757d">แสดง {TOP} อันดับแรกจาก {len(rows)} ตัว ดูทั้งหมดในเว็บ</td></tr>')
        parts.append("</table>")
        text.append("")

    act = [i for i in tracking["items"] if i["status"] == "active" and "pct" in i and i["first_date"] != run_date]
    if act:
        best = sorted(act, key=lambda i: -i["pct"])[:5]
        worst = sorted(act, key=lambda i: i["pct"])[:5]
        parts.append('<h3 style="margin:18px 0 6px">ความคืบหน้าหุ้นที่ติดตามอยู่ (จากราคาปิดวันแรกที่เข้าเงื่อนไข)</h3>')
        parts.append('<table style="border-collapse:collapse;width:100%"><tr>' + "".join(
            f'<th style="{css_th}">{h}</th>' for h in ["", "หุ้น", "วันแรก", "ราคาเข้า", "ล่าสุด", "% เปลี่ยน", "สูงสุด/ต่ำสุด %"]) + "</tr>")
        for tag, group in (("🔼 ดีสุด", best), ("🔽 แย่สุด", worst)):
            for k, i in enumerate(group):
                color = "#198754" if i["pct"] >= 0 else "#dc3545"
                parts.append("<tr>" + "".join(f'<td style="{css_td}">{c}</td>' for c in [
                    tag if k == 0 else "", f"<b>{_link(i['symbol'])}</b>", _e(i["first_date"]),
                    f'{i["entry_price"]:,.2f}', f'{i["last_price"]:,.2f}',
                    f'<b style="color:{color}">{i["pct"]:+.2f}%</b>', f'{i["max_pct"]:+.1f} / {i["min_pct"]:+.1f}']) + "</tr>")
        parts.append("</table>")
        wins = sum(1 for i in act if i["pct"] > 0)
        parts.append(f'<div style="font-size:13px;color:#495057;margin-top:6px">กำลังบวก {wins}/{len(act)} ตัว | เฉลี่ย {sum(i["pct"] for i in act)/len(act):+.2f}%</div>')

    if pages_url:
        parts.append(f'<p style="margin-top:16px"><a href="{_e(pages_url)}" style="background:#0a58ca;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none">เปิดเว็บติดตามย้อนหลัง + ราคาล่าสุด</a></p>')
        text.append(f"เว็บติดตาม: {pages_url}")
    if missing:
        parts.append(f'<div style="font-size:12px;color:#adb5bd">หมายเหตุ: ดึงราคาไม่ได้ {missing} รายการ (ดูรายชื่อในเว็บ/ไฟล์ latest.json)</div>')
    parts.append(f'<hr style="border:none;border-top:1px solid #dee2e6;margin-top:18px"><div style="font-size:12px;color:#868e96">{_e(DISCLAIMER)}</div></div>')
    text.append(DISCLAIMER)
    return subject, "".join(parts), "\n".join(text)


def send_email(subject, html_body, text_body, user, password, to_list):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = ", ".join(to_list)
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(user, password)
        s.send_message(msg)

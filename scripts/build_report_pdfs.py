import html
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# Register DejaVuSans straight from matplotlib (guarantees ₹, −, →, ≥ glyph support)
FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DV", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DV-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DV-Italic", str(FONT_DIR / "DejaVuSans-Oblique.ttf")))
pdfmetrics.registerFontFamily(
    "DV", normal="DV", bold="DV-Bold", italic="DV-Italic", boldItalic="DV-Bold"
)

REPORT_DIR = Path("report")
CHARTS_DIR = REPORT_DIR / "charts"
CLEAN_DIR = Path("data/cleaned")

# Palette
NAVY = colors.HexColor("#1B365D")
TEAL = colors.HexColor("#008080")
CORAL = colors.HexColor("#D9534F")
AMBER = colors.HexColor("#C27D00")
GREEN = colors.HexColor("#2E8B57")
SLATE = colors.HexColor("#475569")
INK = colors.HexColor("#1E293B")
LIGHT_BG = colors.HexColor("#F3F6FA")
GREEN_BG = colors.HexColor("#EFF8F3")
WARN_BG = colors.HexColor("#FDF3F2")
BORDER = colors.HexColor("#CBD5E1")

PAGE_W, PAGE_H = A4
MARGIN_X = 13 * mm
MARGIN_Y = 10 * mm
CONTENT_W = PAGE_W - 2 * MARGIN_X

S = {
    "cover_kicker": ParagraphStyle("ck", fontName="DV-Bold", fontSize=8.5, leading=11, textColor=colors.HexColor("#80CBC4")),
    "cover_title": ParagraphStyle("ct", fontName="DV-Bold", fontSize=24, leading=29, textColor=colors.white),
    "cover_sub": ParagraphStyle("cs", fontName="DV", fontSize=11, leading=15, textColor=colors.HexColor("#DCE6F2")),
    "banner_t": ParagraphStyle("bt", fontName="DV-Bold", fontSize=14.2, leading=17.2, textColor=colors.white),
    "banner_s": ParagraphStyle("bs", fontName="DV", fontSize=7.8, leading=10.5, textColor=colors.HexColor("#DCE6F2")),
    "h1": ParagraphStyle("h1", fontName="DV-Bold", fontSize=12.5, leading=15.5, textColor=NAVY, spaceBefore=6, spaceAfter=4),
    "h2": ParagraphStyle("h2", fontName="DV-Bold", fontSize=9.6, leading=12.0, textColor=NAVY, spaceBefore=5.5, spaceAfter=2.2),
    "body": ParagraphStyle("body", fontName="DV", fontSize=7.55, leading=10.35, textColor=INK, spaceAfter=2.6),
    "body_r": ParagraphStyle("body_r", fontName="DV", fontSize=8.2, leading=11.4, textColor=INK, spaceAfter=3.6),
    "small": ParagraphStyle("small", fontName="DV", fontSize=6.6, leading=8.8, textColor=SLATE, spaceAfter=1.5),
    "caption": ParagraphStyle("cap", fontName="DV-Italic", fontSize=6.9, leading=9.0, textColor=SLATE, alignment=TA_CENTER, spaceBefore=2, spaceAfter=5),
    "kpi_val": ParagraphStyle("kv", fontName="DV-Bold", fontSize=11.4, leading=13.2, textColor=NAVY, alignment=TA_CENTER),
    "kpi_lbl": ParagraphStyle("kl", fontName="DV", fontSize=6.4, leading=8.0, textColor=SLATE, alignment=TA_CENTER),
    "th": ParagraphStyle("th", fontName="DV-Bold", fontSize=6.55, leading=8.2, textColor=colors.white),
    "th_c": ParagraphStyle("th_c", fontName="DV-Bold", fontSize=6.55, leading=8.2, textColor=colors.white, alignment=TA_CENTER),
    "th_r": ParagraphStyle("th_r", fontName="DV-Bold", fontSize=6.55, leading=8.2, textColor=colors.white, alignment=TA_RIGHT),
    "td": ParagraphStyle("td", fontName="DV", fontSize=6.35, leading=8.0, textColor=INK),
    "td_r": ParagraphStyle("td_r", fontName="DV", fontSize=6.35, leading=8.0, textColor=INK, alignment=TA_RIGHT),
    "td_c": ParagraphStyle("td_c", fontName="DV", fontSize=6.35, leading=8.0, textColor=INK, alignment=TA_CENTER),
    "sql": ParagraphStyle("sql", fontName="DV", fontSize=5.5, leading=7.1, textColor=colors.HexColor("#334155")),
    "callout": ParagraphStyle("co", fontName="DV-Bold", fontSize=8.0, leading=10.6, textColor=NAVY),
}


def esc(val):
    if pd.isna(val):
        return "—"
    return html.escape(str(val))


def fmt_p(p):
    try:
        v = float(p)
    except Exception:
        return esc(p)
    if v == 0.0:
        return "<1e-300"
    if v < 0.0001:
        return f"{v:.2e}"
    return f"{v:.4f}"


def fmt_inr(v, dec=2):
    v = float(v)
    sign = "−" if v < 0 else ""
    return f"{sign}₹{abs(v):,.{dec}f}"


def make_banner(title, subtitle, width=CONTENT_W):
    t = Table([[Paragraph(title, S["banner_t"])], [Paragraph(subtitle, S["banner_s"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (0, 0), 7),
        ("BOTTOMPADDING", (0, 0), (0, 0), 1),
        ("TOPPADDING", (0, 1), (0, 1), 1),
        ("BOTTOMPADDING", (0, 1), (0, 1), 6),
        ("LINEBELOW", (0, 1), (0, 1), 2.2, TEAL),
    ]))
    return t


def add_chart(els, filename, caption, max_w=CONTENT_W, max_h=82 * mm):
    path = CHARTS_DIR / filename
    if not path.exists():
        els.append(Paragraph(f"[Chart not found: {esc(filename)}]", S["small"]))
        return
    from PIL import Image as PILImage
    with PILImage.open(path) as im:
        iw, ih = im.size
    ratio = ih / float(iw)
    w = max_w
    h = w * ratio
    if h > max_h:
        h = max_h
        w = h / ratio
    img = Image(str(path), width=w, height=h)
    img.hAlign = "CENTER"
    els.append(KeepTogether([img, Paragraph(caption, S["caption"])]))


def styled_table(rows, col_widths, aligns=None, hdr_color=NAVY, pad_v=2.8, pad_h=3.2):
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), hdr_color),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), pad_h),
        ("RIGHTPADDING", (0, 0), (-1, -1), pad_h),
        ("TOPPADDING", (0, 0), (-1, -1), pad_v),
        ("BOTTOMPADDING", (0, 0), (-1, -1), pad_v),
    ]
    if aligns:
        for col_i, al in enumerate(aligns):
            cmds.append(("ALIGN", (col_i, 0), (col_i, -1), al))
    t.setStyle(TableStyle(cmds))
    return t


def build_cfo_memo_elements():
    """Exact 1-page CFO Decision Memo (M6)."""
    els = []
    els.append(make_banner(
        "CFO Decision Memo: Zippto Night Owl (00:00–04:00 IST)",
        "To: CFO & Leadership Team   |   From: Data Analytics   |   Date: 23 Dec 2026   |   Window: W1–W16 (3 Aug – 22 Nov 2026)",
    ))
    els.append(Spacer(1, 5))

    verdict = Table([[Paragraph(
        "DECISION: FIX — Do Not Scale As-Is, Do Not Kill.  <font name='DV' size='7.45'>"
        "End blanket free delivery immediately (restore the ₹25 night fee), keep Bengaluru open (profitable at ₹25), "
        "apply a minor fee/MOV tweak in Mumbai, and run a 30-day 4→2 hub-store pilot in Gurugram &amp; Hyderabad "
        "(pause overnight hours if retention falls below 87%).</font>",
        S["callout"],
    )]], colWidths=[CONTENT_W])
    verdict.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), GREEN_BG),
        ("LINEBEFORE", (0, 0), (0, -1), 4, TEAL),
        ("BOX", (0, 0), (-1, -1), 0.5, TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 5.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
    ]))
    els.append(verdict)
    els.append(Spacer(1, 5))

    kpis = [
        ("−₹21.52 / ord", "Night CM (vs +₹97.17 Day)\nTotal 8-wk loss: −₹6.32L"),
        ("−0.03% (W16)", "Free Del. Lift by Week 16\n(Decayed from +36.6% in W9)"),
        ("85.72%", "Night Repeat Rate (Q8)\n7,687 / 8,968 buyers (2+ orders)"),
        ("+₹7.01L / 8 wks", "Swing: S0 (−₹6.32L) → S2\n(+₹0.69L, pause HYD & GUR)"),
    ]
    cw = CONTENT_W / 4.0
    kt = Table(
        [
            [Paragraph(v, S["kpi_val"]) for v, _ in kpis],
            [Paragraph(l.replace("\n", "<br/>"), S["kpi_lbl"]) for _, l in kpis],
        ],
        colWidths=[cw] * 4,
    )
    kt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("LINEABOVE", (0, 0), (-1, 0), 1.8, NAVY),
        ("TOPPADDING", (0, 0), (-1, 0), 5),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
        ("TOPPADDING", (0, 1), (-1, 1), 1),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 4),
    ]))
    els.append(kt)

    els.append(Paragraph("Why Both CFO and Growth Are Partly Right", S["h2"]))
    els.append(Paragraph(
        "The CFO is right that nights burn cash today: Night Owl lost <b>₹6.32L over 8 weeks</b> (≈ −₹41.0L annualized) while Day generated <b>+₹1.40 Cr</b>. "
        "Growth is right that demand is real and incremental: launch lifted total weekly orders by <b>+21.1%</b> with flat Day orders (+0.8%), "
        "<b>₹9.06 Cr annualized gross GMV</b>, and an <b>85.7% repeat rate</b>. Shutting Night Owl wastes a sticky market; scaling as-is multiplies avoidable fixed-cost and subsidy losses.",
        S["body"],
    ))

    els.append(Paragraph("3 Pieces of Evidence Driving the Decision", S["h2"]))
    ev_items = [
        ("1. Fixed-Store Density Explains City Losses, Not Lack of Demand:",
         "At ₹25 fee (var. CM ≈ ₹62/ord), breakeven requires <b>~37.1 orders/store-night</b> (vs 47.2 blended and 61.7 at ₹0 fee). "
         "Under Control-rate demand across 4 stores/city, <b>Bengaluru is already profitable (+₹75,430, 42.6 ord/sn)</b> and <b>Mumbai is near breakeven (−₹6,086, 36.7 ord/sn — just ₹0.74/order short)</b>. "
         "Gurugram (−₹226,502, 21.1 ord/sn) and Hyderabad (−₹210,871, 21.5 ord/sn; worst actual unit loss at −₹52.14/ord) cause 100%+ of the deficit. "
         "Night also carries 2.72% GMV refunds (1.5× Day's 1.81%), unrelated to lateness (on-time 4.68% vs late 4.40%)."),
        ("2. Free Delivery Destroys Margin — and Its Lift Completely Faded:",
         "In the 42,000-user randomized test (SRM p = 0.34, pre-launch A/A p = 0.83), free delivery lifted 8-week orders/user by <b>+14.85%</b> (0.7467 vs 0.6501, p = 1.66e-10) "
         "with zero effect on buyer conversion (21.53% vs 21.18%, <b>p = 0.38 N.S.</b>) or AOV (+₹0.99, <b>p = 0.71 N.S.</b>). It cut variable CM by <b>₹24.73/order</b> and <b>₹12.48/assigned user</b> (p = 5.5e-48). "
         "Weekly lift decayed at <b>−4.26 pp/week</b> (R² = 0.81, p = 0.0022): from <b>+36.6% (W9)</b> to <b>+7.5% (W15, N.S.)</b> and <b>−0.03% (W16, p = 0.99)</b> — "
         "while margin loss per user grew nearly 3× (W9 −₹0.77 → W16 −₹2.17). Ending free delivery sacrifices minimal steady-state volume while recovering ₹2.63L–₹3.94L per 8 weeks."),
        ("3. Demand Is Non-Cannibalizing, Standalone, and Stable Near ~3,538/wk:",
         "Day orders showed zero cannibalization (RCT p = 0.28). Our Bonus 1 DiD check confirms night buyers do <i>not</i> order more during the day (DiD −0.053, p = 0.09) — "
         "so Night Owl must stand on its own P&amp;L. Backtested 4-week forecast (W17–W20, MAPE 3.91%) projects <b>~14,152 night orders</b> "
         "(95% PI: 3,258–3,818 in W17 → 2,978–4,098 in W20), losing <b>−₹3.41L in 4 weeks</b> unchanged vs <b>−₹1.53L</b> steady-state after ending free delivery (before HYD/GUR right-sizing)."),
    ]
    for title, desc in ev_items:
        els.append(Paragraph(f"<b>{title}</b> {desc}", S["body"]))

    els.append(Paragraph("8-Week Profit Turnaround Scenarios (56 Nights, Post-Launch Demand Basis)", S["h2"]))
    st_data = [
        [Paragraph(h, S["th"]) for h in ["Scenario", "Stores", "Est. Orders", "8-Wk Night CM", "Annualized", "Swing vs S0", "Operational Note"]],
        [Paragraph(x, S["td"]) for x in ["S0: Status Quo (50% Free Del.)", "16", "29,343", "−₹6,31,513", "−₹41.0L", "—", "Current burn rate"]],
        [Paragraph(x, S["td"]) for x in ["S1: ₹25 Fee Everywhere", "16", "27,308*", "−₹3,68,029", "−₹23.9L", "+₹2.63L", "BLR +₹75k; MUM −₹6k; HYD/GUR lose"]],
        [Paragraph(x, S["td"]) for x in ["S2: ₹25 Fee + Pause HYD & GUR", "8", "17,772", "+₹69,344", "+₹4.5L", "+₹7.01L", "Conservative profitable floor"]],
        [Paragraph(x, S["td"]) for x in ["S3: ₹25 Fee + HYD/GUR 4→2 Hubs", "12", "27,308*", "+₹1,47,171**", "+₹9.6L**", "+₹7.79L**", "Needs ≥84.6% HYD / ≥89.2% GUR ret."]],
    ]
    st_tbl = Table(st_data, colWidths=[49 * mm, 12 * mm, 17 * mm, 23 * mm, 19 * mm, 19 * mm, 45 * mm])
    st_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("BACKGROUND", (0, 3), (-1, 3), GREEN_BG),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("ALIGN", (1, 0), (5, -1), "RIGHT"),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    els.append(st_tbl)
    els.append(Paragraph(
        "*Uses conservative 8-wk Control order rate (0.6501/user); if W16 steady-state retention (~100%) holds, S1 improves by another ~₹1.30L/8 wks (−₹2.38L at 16 stores).  "
        "**S3 is an upper bound assuming 100% of HYD/GUR demand transfers to 2 hub stores/city with no SLA erosion.",
        S["small"],
    ))

    els.append(Paragraph("Key Risks, Unknowns & 30–60–90 Day Action Plan", S["h2"]))
    risks = Table([
        [Paragraph("<b>Key Risks &amp; Analytical Limits</b>", S["th"]), Paragraph("<b>30–60–90 Day Execution &amp; Mitigations</b>", S["th"])],
        [
            Paragraph(
                "• <b>Hub Consolidation Drop-off:</b> Halving HYD/GUR stores lengthens rider distance; if combined demand drops &gt;13.1%, S3 trails S2.<br/>"
                "• <b>No Refund Reason Codes:</b> Cannot pinpoint SKU/picking causes behind Night's 1.5× refund rate (identical on-time vs late).<br/>"
                "• <b>Single Fee Tested &amp; 8-Wk Horizon:</b> Only ₹0 vs ₹25 tested; no competitor night pricing, LTV beyond W16, or shift constraints.<br/>"
                "• <b>Signup Imbalance Note:</b> FD users signed up +2.95 days later (p = 0.0088; not sig. after Bonferroni α = 0.0071 across 7 checks).",
                S["td"],
            ),
            Paragraph(
                "• <b>Days 1–14 (Stop Bleed):</b> Restore ₹25 night fee everywhere. A/B test a MOV ≥ ₹599 waiver (lifting ₹475 AOV) and evaluate capping NIGHT15 (18% share, ₹3.18L disc. / ₹70k margin hit).<br/>"
                "• <b>Days 15–45 (Right-Size):</b> Keep Bengaluru open; nudge Mumbai (+₹5 fee or MOV) to clear its ₹6k gap; pilot 4→2 hubs in HYD &amp; GUR with hard kill-switch to S2 if retention &lt;87% or delivery &gt;15 min.<br/>"
                "• <b>Days 30–90 (Fix Leakage):</b> Add mandatory refund reason codes, night-shift photo-packed QA, and fresh-item cutoffs targeting 2.72% → 1.81% GMV refunds.",
                S["td"],
            ),
        ],
    ], colWidths=[92 * mm, 92 * mm])
    risks.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), CORAL),
        ("BACKGROUND", (1, 0), (1, 0), TEAL),
        ("BACKGROUND", (0, 1), (0, 1), WARN_BG),
        ("BACKGROUND", (1, 1), (1, 1), GREEN_BG),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5.5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    els.append(risks)

    els.append(Spacer(1, 4))
    els.append(HRFlowable(width="100%", thickness=0.5, color=BORDER))
    els.append(Spacer(1, 2))
    els.append(Paragraph(
        "Data basis: PostgreSQL clean schema (316,981 delivered orders; 3,702 dup IDs &amp; 900 test orders removed; 102,224 UTC→IST timestamps; "
        "10,005 refunds linked to parent orders; 896 store-nights × ₹2,300 fixed cost). Full SQL, A/B checks &amp; charts: companion Report PDF &amp; live Streamlit dashboard.",
        S["small"],
    ))
    return els


def footer_cb(canvas, doc, label):
    canvas.saveState()
    canvas.setFont("DV", 6.5)
    canvas.setFillColor(SLATE)
    canvas.drawString(MARGIN_X, 6.0 * mm, label)
    canvas.drawRightString(PAGE_W - MARGIN_X, 6.0 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_standalone_cfo_pdf():
    out = REPORT_DIR / "Zippto_Night_Owl_CFO_Memo_1Page.pdf"
    page_counter = {"n": 0}

    def on_pg(c, d):
        page_counter["n"] += 1
        footer_cb(c, d, "Zippto Night Owl — M6 1-Page CFO Memo  |  23 Dec 2026")

    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_Y,
        bottomMargin=10.5 * mm,
        title="Zippto Night Owl — 1-Page CFO Memo",
    )
    doc.build(build_cfo_memo_elements(), onFirstPage=on_pg, onLaterPages=on_pg)
    assert page_counter["n"] == 1, f"CFO Memo overflowed to {page_counter['n']} pages!"
    print(f"SAVED: {out} (EXACT {page_counter['n']} PAGE)")


def build_full_report_pdf():
    # Load all verified CSVs
    dq = pd.read_csv(CLEAN_DIR / "dq_audit.csv")
    ans = pd.read_csv(REPORT_DIR / "m2_answers_q1_q12.csv")
    hb = pd.read_csv(REPORT_DIR / "m2_hour_band_unit_economics.csv")
    chb = pd.read_csv(REPORT_DIR / "m2_city_hour_band_unit_economics.csv")
    sc = pd.read_csv(REPORT_DIR / "m4_experiment_scorecard.csv")
    wk_exp = pd.read_csv(REPORT_DIR / "m4_weekly_novelty.csv")
    b1 = pd.read_csv(REPORT_DIR / "bonus1_day_spillover_did.csv")
    b2_bt = pd.read_csv(REPORT_DIR / "bonus2_forecast_backtest.csv")
    b2_fc = pd.read_csv(REPORT_DIR / "bonus2_forecast_w17_w20.csv")

    els = []

    # --- PAGE 1: COVER ---
    cover = Table(
        [
            [Spacer(1, 34 * mm)],
            [Paragraph("ROUND 2  ·  DATA ANALYST (GEN AI)  ·  FINAL REPORT", S["cover_kicker"])],
            [Spacer(1, 6)],
            [Paragraph("Zippto Night Owl", S["cover_title"])],
            [Paragraph("Are Late-Night Orders Making or Losing Money?", ParagraphStyle("cs2", fontName="DV-Bold", fontSize=14.5, leading=19, textColor=colors.HexColor("#80CBC4")))],
            [Spacer(1, 10)],
            [Paragraph(
                "16-Week End-to-End Profitability, Data Quality, A/B Experimentation, "
                "Novelty Decay, Spillover &amp; Demand Forecast Analysis (3 Aug – 22 Nov 2026)",
                S["cover_sub"],
            )],
            [Spacer(1, 22 * mm)],
            [HRFlowable(width="100%", thickness=1.5, color=TEAL)],
            [Spacer(1, 6 * mm)],
            [Paragraph(
                "<b>Headline Verdict: FIX — Do Not Scale As-Is, Do Not Kill</b><br/>"
                "Night Owl generated incremental demand (+21.1% weekly order jump, 85.72% repeat rate), "
                "but lost ₹6.32L over 8 weeks (−₹21.52/order). Ending blanket free delivery (whose lift faded to −0.03% by Week 16) "
                "and right-sizing Gurugram &amp; Hyderabad flips Night Owl profitable (+₹0.69L to +₹1.47L / 8 weeks).",
                ParagraphStyle("covb", fontName="DV", fontSize=9.2, leading=13.5, textColor=colors.white),
            )],
            [Spacer(1, 52 * mm)],
            [Paragraph(
                "<b>Stack:</b> PostgreSQL 19 · Python · SQL · Matplotlib · ReportLab · Streamlit · Power BI Star Schema<br/>"
                "<b>Repository:</b> https://github.com/shivom51/zippto-night-owl-analysis<br/>"
                "<b>Dataset:</b> 340,249 raw order rows → 316,981 clean delivered orders  |  42,000 experiment users  |  16 night stores<br/>"
                "<b>Report Date:</b> 23 December 2026",
                ParagraphStyle("covf", fontName="DV", fontSize=8.0, leading=12.0, textColor=colors.HexColor("#CBD5E1")),
            )],
            [Spacer(1, 26 * mm)],
        ],
        colWidths=[CONTENT_W],
    )
    cover.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING", (0, 0), (-1, -1), 16),
    ]))
    els.append(cover)
    els.append(PageBreak())

    # --- PAGE 2: 1-PAGE CFO MEMO (M6) ---
    els.extend(build_cfo_memo_elements())
    els.append(PageBreak())

    # --- SECTION 1: M1 DATA QUALITY ---
    els.append(make_banner(
        "Section 1 · M1 Data Quality & Reconciliation Audit",
        "Every planted trap detected, quantified (before → after), and resolved deterministically in PostgreSQL (`sql/01_clean_m1.sql`).",
    ))
    els.append(Spacer(1, 5))
    els.append(Paragraph(
        "Key planted issues resolved: <b>(1) Mixed UTC/IST timestamps</b> — 102,224 legacy_pos rows carried trailing 'Z' UTC timestamps and were converted to Asia/Kolkata (+05:30), critical for accurately assigning the 00:00–04:00 IST window; "
        "<b>(2) Duplicate order IDs</b> — 3,702 rows removed (1,133 exact full-row duplicates + 2,569 cross-system/spelling variants missed by naive drop_duplicates()); "
        "<b>(3) City spelling variants</b> — 102,359 rows standardized across 13 raw variants into 4 canonical cities; "
        "<b>(4) Refunds as negative (-R) rows</b> — 10,005 clean refund rows attributed to parent delivered orders via base_order_id (preventing 4,303 night/day timestamp flips); "
        "<b>(5) Test orders</b> — 900 unique C_TEST_QA / is_test rows removed (917 raw pre-dedup).",
        S["body_r"],
    ))

    dq_rows = [[Paragraph(h, S["th"]) for h in ["#", "Audit Metric", "Count", "Notes / Fix Applied"]]]
    for _, r in dq.iterrows():
        val_txt = f"{int(r['value']):,}" if pd.notna(r["value"]) and float(r["value"]).is_integer() else esc(r["value"])
        dq_rows.append([
            Paragraph(esc(r["step_order"]), S["td_c"]),
            Paragraph(esc(r["metric"]), S["td"]),
            Paragraph(val_txt, S["td_r"]),
            Paragraph(esc(r["notes"]), S["td"]),
        ])
    els.append(styled_table(dq_rows, [8 * mm, 64 * mm, 20 * mm, 92 * mm], ["CENTER", "LEFT", "RIGHT", "LEFT"], pad_v=2.3))
    els.append(Spacer(1, 4))
    add_chart(els, "01_weekly_orders_launch_inflection.png", "Figure 1: Weekly delivered orders (W1–W16). Launch at W9 lifted total weekly volume +21.1% with flat Day orders (+0.8%).", max_h=72 * mm)
    els.append(PageBreak())

    # --- SECTION 2: M2 UNIT ECONOMICS BY HOUR BAND & CITY ---
    els.append(make_banner(
        "Section 2 · M2 Unit Economics by Hour Band & City",
        "Full build-up: GMV → Discount → 22% Goods Margin + Delivery Fee = Net Revenue − Rider − Packaging − Night Store Overhead = CM.",
    ))
    els.append(Spacer(1, 5))
    els.append(Paragraph(
        "Are night orders margin-positive? <b>No — at −₹21.52/order (−₹631,513 total over 8 weeks).</b> "
        "In contrast, 06–22 Day Core earns <b>+₹97.98/order</b> and 22–24 Late Evening earns <b>+₹90.02/order</b> (04–06 Early Morning has 0 orders). "
        "Three stacked headwinds hit Night: lower AOV (−₹100.20 vs Day), higher rider tier (₹58 vs ₹34/₹42), and fixed overnight store cost (896 store-nights × ₹2,300 = ₹20.61L, or ₹70.23/order).",
        S["body_r"],
    ))

    hb_hdr = ["Hour Band", "Orders", "Share", "AOV", "Disc.", "22% Mrg", "Fee", "Net Rev", "Rider", "Pack", "Store", "CM/Ord", "Total CM", "On-Time", "Ref %"]
    hb_rows = [[Paragraph(h, S["th_r"] if i > 0 else S["th"]) for i, h in enumerate(hb_hdr)]]
    for _, r in hb.iterrows():
        hb_rows.append([
            Paragraph(esc(r["hour_band"]), S["td"]),
            Paragraph(f"{int(r['orders']):,}", S["td_r"]),
            Paragraph(f"{r['order_share_pct']:.1f}%", S["td_r"]),
            Paragraph(f"₹{r['avg_gmv']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_discount']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_goods_margin_22pct']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_delivery_fee']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_net_revenue']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_rider_cost']:.0f}", S["td_r"]),
            Paragraph(f"₹{r['avg_packaging_cost']:.0f}", S["td_r"]),
            Paragraph(f"₹{r['avg_night_store_cost']:.1f}", S["td_r"]),
            Paragraph(f"<b>{fmt_inr(r['cm_per_order'])}</b>", S["td_r"]),
            Paragraph(fmt_inr(r["total_cm"], 0), S["td_r"]),
            Paragraph(f"{r['on_time_pct']:.1f}%", S["td_r"]),
            Paragraph(f"{r['refund_gmv_pct']:.2f}%", S["td_r"]),
        ])
    els.append(styled_table(
        hb_rows,
        [24*mm, 12*mm, 10*mm, 11*mm, 10*mm, 12*mm, 10*mm, 12*mm, 9.5*mm, 8.5*mm, 10*mm, 13*mm, 18*mm, 12*mm, 12*mm],
        ["LEFT"] + ["RIGHT"] * 14,
        pad_h=1.8,
        pad_v=2.6,
    ))
    els.append(Spacer(1, 5))

    els.append(Paragraph("City × Hour Band Contribution Margin per Order (W9–W16)", S["h2"]))
    chb_rows = [[Paragraph(h, S["th_r"] if i > 1 else S["th"]) for i, h in enumerate(["City", "Hour Band", "Orders", "AOV", "Fee", "Net Rev", "Rider", "Pack", "Store", "CM / Ord", "On-Time", "Refund %"])]]
    for _, r in chb.iterrows():
        chb_rows.append([
            Paragraph(esc(r["city"]), S["td"]),
            Paragraph(esc(r["hour_band"]), S["td"]),
            Paragraph(f"{int(r['orders']):,}", S["td_r"]),
            Paragraph(f"₹{r['avg_gmv']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_delivery_fee']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_net_revenue']:.1f}", S["td_r"]),
            Paragraph(f"₹{r['avg_rider_cost']:.0f}", S["td_r"]),
            Paragraph(f"₹{r['avg_packaging_cost']:.0f}", S["td_r"]),
            Paragraph(f"₹{r['avg_night_store_cost']:.1f}", S["td_r"]),
            Paragraph(f"<b>{fmt_inr(r['cm_per_order'])}</b>", S["td_r"]),
            Paragraph(f"{r['on_time_pct']:.1f}%", S["td_r"]),
            Paragraph(f"{r['refund_gmv_pct']:.2f}%", S["td_r"]),
        ])
    els.append(styled_table(
        chb_rows,
        [20*mm, 27*mm, 13*mm, 14*mm, 12*mm, 15*mm, 12*mm, 11*mm, 14*mm, 17*mm, 15*mm, 14*mm],
        ["LEFT", "LEFT"] + ["RIGHT"] * 10,
        pad_h=2.4,
        pad_v=2.0,
    ))
    els.append(Spacer(1, 3))
    els.append(Paragraph(
        "<b>Sensitivity Check on Q6 Night CM (−₹21.52):</b> 57-night grid (incl. Nov 23 refund spillover) = −₹22.78/ord; "
        "deducting 22% goods margin on refunded GMV = −₹24.36/ord; assuming 100% unrecoverable refund loss = −₹34.44/ord. "
        "<b>Conclusion holds under every method.</b>",
        S["small"],
    ))
    els.append(Spacer(1, 4))
    add_chart(els, "07_hour_band_unit_economics.png", "Figure 2: Unit economics waterfall by hour band (04–06 had 0 orders).", max_h=68 * mm)
    add_chart(els, "02_night_unit_economics_per_order.png", "Figure 3: Night vs Day per-order bridge highlighting fixed store overhead (−₹70.23/ord) and rider premium.", max_h=68 * mm)
    add_chart(els, "03_city_breakeven_matrix.png", "Figure 4: City density vs breakeven orders/store-night at ₹25 fee (37.1), blended (47.2), and ₹0 Free Del (61.7).", max_h=68 * mm)
    add_chart(els, "05_hourly_demand_and_refund_rate.png", "Figure 5: Hourly demand & refund rate (IST). Night on-time (80.3%) masks a 15-min SLA vs Day's 10-min (actual 12.51 vs 9.12 min); refunds are flat across on-time (4.68%) and late (4.40%) night orders.", max_h=68 * mm)
    els.append(PageBreak())

    # --- SECTION 3: M3 OFFICIAL 12 QUESTIONS ANSWER TABLE ---
    els.append(make_banner(
        "Section 3 · M3 Official Answer Table (Q1–Q12 with Exact SQL)",
        "All answers evaluated on cleaned, delivered orders in PostgreSQL (`clean` schema). Night = 00:00–03:59 IST; Since Launch = ≥28 Sep 2026.",
    ))
    els.append(Spacer(1, 5))
    q_rows = [[Paragraph(h, S["th"]) for h in ["Q#", "Business Question", "Answer", "SQL Query Summary"]]]
    for _, r in ans.iterrows():
        q_rows.append([
            Paragraph(f"<b>{esc(r['question_id'])}</b>", S["td_c"]),
            Paragraph(esc(r["question"]), S["td"]),
            Paragraph(f"<b>{esc(r['answer'])}</b>", S["td"]),
            Paragraph(esc(r["sql_summary"]), S["sql"]),
        ])
    els.append(styled_table(q_rows, [9*mm, 49*mm, 44*mm, 82*mm], ["CENTER", "LEFT", "LEFT", "LEFT"], pad_v=3.0, pad_h=3.0))
    els.append(Spacer(1, 4))
    els.append(Paragraph(
        "Full formatted multi-line SQL queries are published in <b>report/answer_table.md</b> and <b>sql/02_metrics_m2.sql</b>.",
        S["small"],
    ))
    els.append(PageBreak())

    # --- SECTION 4: M4 EXPERIMENT READOUT & NOVELTY EFFECT ---
    els.append(make_banner(
        "Section 4 · M4 Free Delivery A/B Experiment & Novelty Decay (n = 42,000)",
        "Randomisation checks, ITT & cluster-robust effects (95% CIs + p-values), and week-by-week novelty test (W9–W16).",
    ))
    els.append(Spacer(1, 5))
    els.append(Paragraph("Randomisation & Balance Checks", S["h2"]))
    bal_rows = [
        [Paragraph(h, S["th"]) for h in ["Check", "Free Delivery (n=21,098)", "Control (n=20,902)", "Diff / Stat", "p-value", "Status"]],
        [Paragraph(x, S["td"]) for x in ["Sample Ratio Mismatch (50/50)", "21,098 (50.23%)", "20,902 (49.77%)", "χ² = 0.9147", "0.3389", "PASS"]],
        [Paragraph(x, S["td"]) for x in ["City Balance (4 cities)", "Balanced", "Balanced", "χ² = 2.4062", "0.4925", "PASS"]],
        [Paragraph(x, S["td"]) for x in ["Signup Date (days since min)", "201.38", "198.43", "+2.95 d", "0.0088", "NOTE*"]],
        [Paragraph(x, S["td"]) for x in ["Pre-launch Orders / User (W1–W8)", "3.4076", "3.4141", "−0.0065", "0.8257", "PASS"]],
        [Paragraph(x, S["td"]) for x in ["Pre-launch GMV / User", "₹1,961.78", "₹1,972.91", "−₹11.13", "0.5337", "PASS"]],
        [Paragraph(x, S["td"]) for x in ["Pre-launch AOV (cluster-robust)", "₹575.71", "₹577.87", "−₹2.16", "0.1379", "PASS"]],
        [Paragraph(x, S["td"]) for x in ["Pre-launch Refund Order %", "3.05%", "2.99%", "+0.06 pp", "0.5186", "PASS"]],
    ]
    els.append(styled_table(bal_rows, [49*mm, 34*mm, 31*mm, 24*mm, 21*mm, 25*mm], ["LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "CENTER"], pad_v=2.2))
    els.append(Paragraph("*Flagged honestly: p = 0.0088 &lt; 0.05 raw, but NOT significant after Bonferroni correction across 7 balance checks (α = 0.05 / 7 = 0.0071). All 4 pre-launch behavioral KPIs pass cleanly.", S["small"]))

    els.append(Paragraph("Experiment Scorecard (8-Week Post-Launch, W9–W16)", S["h2"]))
    sc_rows = [[Paragraph(h, S["th_r"] if i not in (0, 7) else S["th"]) for i, h in enumerate(["Metric", "FD", "CTRL", "Diff", "95% CI", "Lift %", "p-value", "Sig?"])]]
    for _, r in sc.iterrows():
        sig_txt = "YES" if bool(r["significant_5pct"]) else "NO"
        sc_rows.append([
            Paragraph(esc(r["metric"]), S["td"]),
            Paragraph(f"{r['free_delivery']:,.2f}" if abs(r["free_delivery"]) >= 5 else f"{r['free_delivery']:.4f}", S["td_r"]),
            Paragraph(f"{r['control']:,.2f}" if abs(r["control"]) >= 5 else f"{r['control']:.4f}", S["td_r"]),
            Paragraph(f"{r['abs_diff']:+,.2f}" if abs(r["abs_diff"]) >= 0.5 else f"{r['abs_diff']:+.4f}", S["td_r"]),
            Paragraph(f"[{r['ci_95_low']:+.2f}, {r['ci_95_high']:+.2f}]" if abs(r["ci_95_high"]) >= 0.5 else f"[{r['ci_95_low']:+.4f}, {r['ci_95_high']:+.4f}]", S["td_r"]),
            Paragraph(f"{r['rel_lift_pct']:+.2f}%", S["td_r"]),
            Paragraph(fmt_p(r["p_value"]), S["td_r"]),
            Paragraph(sig_txt, S["td_c"]),
        ])
    els.append(styled_table(sc_rows, [56*mm, 17*mm, 17*mm, 16*mm, 31*mm, 16*mm, 19*mm, 12*mm], ["LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "CENTER"], pad_v=2.2, pad_h=2.2))

    els.append(Paragraph("Week-by-Week Novelty Decay (W9–W16, ITT)", S["h2"]))
    nw_rows = [[Paragraph(h, S["th_r"] if i > 0 else S["th_c"]) for i, h in enumerate(["Wk", "FD Ord/U", "CTRL Ord/U", "Diff", "Lift %", "95% CI (Lift %)", "p-value", "CM Diff/U", "CM p"])]]
    for _, r in wk_exp.iterrows():
        nw_rows.append([
            Paragraph(f"W{int(r['week_num'])}", S["td_c"]),
            Paragraph(f"{r['fd_orders_per_user']:.4f}", S["td_r"]),
            Paragraph(f"{r['ctrl_orders_per_user']:.4f}", S["td_r"]),
            Paragraph(f"{r['abs_diff']:+.4f}", S["td_r"]),
            Paragraph(f"<b>{r['rel_lift_pct']:+.2f}%</b>", S["td_r"]),
            Paragraph(f"[{r['rel_lift_ci_lo']:+.1f}%, {r['rel_lift_ci_hi']:+.1f}%]", S["td_r"]),
            Paragraph(fmt_p(r["p_value"]), S["td_r"]),
            Paragraph(f"{fmt_inr(r['cm_diff_per_user'])}", S["td_r"]),
            Paragraph(fmt_p(r["cm_p_value"]), S["td_r"]),
        ])
    els.append(styled_table(nw_rows, [11*mm, 20*mm, 21*mm, 17*mm, 18*mm, 31*mm, 23*mm, 21*mm, 22*mm], ["CENTER"] + ["RIGHT"] * 8, pad_v=2.1))
    els.append(Paragraph(
        "<b>Linear decay slope: −4.26 pp/week (R² = 0.814, p = 0.0022).</b> Late (W15–W16) − Early (W9–W10) DiD = −0.0444 orders/user [−0.0558, −0.0330], p = 2.35e-14. "
        "By W16, free delivery produced <b>zero incremental orders (−0.03%, p = 0.9940)</b> while burning −₹2.17 var. CM per assigned user (nearly 3× W9's −₹0.77).",
        S["small"],
    ))
    els.append(Spacer(1, 3))
    add_chart(els, "04_experiment_volume_vs_margin.png", "Figure 6: Free delivery raised 8-week frequency (+14.85%) without moving conversion (p = 0.38) while destroying −₹12.48 var. CM/user.", max_h=65 * mm)
    add_chart(els, "08_experiment_novelty_weekly.png", "Figure 7: Novelty decay — free delivery lift fell monotonically from +36.6% (W9) to −0.03% (W16).", max_h=67 * mm)
    add_chart(els, "06_profit_turnaround_scenarios.png", "Figure 8: Strategic 8-week Night CM turnaround scenarios (S0 → S3).", max_h=65 * mm)
    els.append(PageBreak())

    # --- SECTION 5: BONUS ANALYSES & M7 AI JUDGMENT ---
    els.append(make_banner(
        "Section 5 · Bonus Analyses (+30 pts) & M7 AI Judgment",
        "Bonus 1: Do night users order more during the day?   |   Bonus 2: 4-week night demand forecast   |   M7: AI Judgment log.",
    ))
    els.append(Spacer(1, 4))
    els.append(Paragraph("Bonus 1: Do Night Users Order More During the Day Too? — Answer: NO", S["h2"]))
    els.append(Paragraph(
        "Naive post-launch comparison shows virtually identical day orders (<b>3.4391 vs 3.4373</b>, p = 0.9602). "
        "Difference-in-Differences adjusting for W1–W8 baseline shows <b>−0.0530</b> [−0.1141, +0.0081] (p = 0.0889, N.S.). "
        "The randomized causal check (FD vs CTRL day-order change) is also non-significant (<b>+0.0392</b>, p = 0.1252). "
        "Implication: Night Owl cannot rely on daytime cross-subsidy — it must break even on its own P&amp;L.",
        S["body"],
    ))
    b1_rows = [[Paragraph(h, S["th_r"] if i > 0 else S["th"]) for i, h in enumerate(["Night Order Bucket", "Users", "Pre-Launch Day Avg", "Post-Launch Day Avg", "Δ Day Orders"])]]
    for _, r in b1.iterrows():
        b1_rows.append([
            Paragraph(esc(r["night_bucket"]), S["td"]),
            Paragraph(f"{int(r['users']):,}", S["td_r"]),
            Paragraph(f"{r['pre_day_avg']:.4f}", S["td_r"]),
            Paragraph(f"{r['post_day_avg']:.4f}", S["td_r"]),
            Paragraph(f"{r['day_change_avg']:+.4f}", S["td_r"]),
        ])
    els.append(styled_table(b1_rows, [45*mm, 24*mm, 39*mm, 40*mm, 36*mm], ["LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"], pad_v=2.2))
    add_chart(els, "09_bonus_day_spillover_did.png", "Figure 9: Pre vs Post day orders by night-order frequency bucket.", max_h=62 * mm)

    els.append(Paragraph("Bonus 2: 4-Week Night Demand Forecast (W17–W20: 23 Nov – 20 Dec 2026)", S["h2"]))
    bt_rows = [[Paragraph(h, S["th_r"] if i > 0 else S["th"]) for i, h in enumerate(["Candidate Model (Train W9–W14, Test W15–W16)", "MAE (ord/day)", "RMSE", "MAPE %"])]]
    for _, r in b2_bt.iterrows():
        bt_rows.append([
            Paragraph(esc(r["model"]), S["td"]),
            Paragraph(f"{r['test_MAE_ord_per_day']:.2f}", S["td_r"]),
            Paragraph(f"{r['test_RMSE']:.2f}", S["td_r"]),
            Paragraph(f"{r['test_MAPE_pct']:.2f}%", S["td_r"]),
        ])
    els.append(styled_table(bt_rows, [100*mm, 30*mm, 27*mm, 27*mm], ["LEFT", "RIGHT", "RIGHT", "RIGHT"], pad_v=2.0))
    els.append(Spacer(1, 3))
    fc_rows = [[Paragraph(h, S["th_r"] if i > 2 else S["th_c"]) for i, h in enumerate(["Week", "Start", "End", "Seasonal Naive Fcst", "95% PI Low", "95% PI High", "OLS Trend Sens."])]]
    for _, r in b2_fc.iterrows():
        fc_rows.append([
            Paragraph(f"W{int(r['week_num'])}", S["td_c"]),
            Paragraph(esc(str(r["week_start"])[:10]), S["td_c"]),
            Paragraph(esc(str(r["week_end"])[:10]), S["td_c"]),
            Paragraph(f"<b>{int(r['forecast_orders']):,}</b>", S["td_r"]),
            Paragraph(f"{int(r['pi_95_low_wk']):,}", S["td_r"]),
            Paragraph(f"{int(r['pi_95_high_wk']):,}", S["td_r"]),
            Paragraph(f"{int(r['ols_trend_orders']):,}", S["td_r"]),
        ])
    els.append(styled_table(fc_rows, [16*mm, 26*mm, 26*mm, 32*mm, 26*mm, 26*mm, 32*mm], ["CENTER", "CENTER", "CENTER", "RIGHT", "RIGHT", "RIGHT", "RIGHT"], pad_v=2.0))
    els.append(Paragraph(
        "<b>4-Week Total: 14,152 night orders</b> (fixed store cost ₹10,30,400 across 16 stores). "
        "Projected 4-wk Night CM: <b>S0 blended −₹3,41,061</b>  |  <b>S1 conservative (93.1% vol) −₹2,14,098</b>  |  <b>S1 W16 steady-state (100% vol) −₹1,53,184</b>.",
        S["small"],
    ))
    add_chart(els, "10_bonus_demand_forecast.png", "Figure 10: W17–W20 night demand forecast (Seasonal Naive W16 repeat + expanding 95% PI) vs OLS trend sensitivity (−1.05 ord/day).", max_h=62 * mm)

    els.append(Paragraph("M7: AI Judgment — Help, Verification & Where AI Was Wrong", S["h2"]))
    m7_rows = [
        [Paragraph(h, S["th"]) for h in ["Dimension", "Specific Project Evidence"]],
        [Paragraph("<b>Where AI Helped</b>", S["td"]),
         Paragraph("Accelerated SQL cleaning &amp; schema design (`01_clean_m1.sql`, `02_metrics_m2.sql`), statistical helpers (Welch t-test, delta-method user-clustered AOV/CM ratio, expanding PI), 300-DPI Matplotlib charts, and structuring the CFO memo &amp; Streamlit dashboard.", S["td"])],
        [Paragraph("<b>How I Verified It</b>", S["td"]),
         Paragraph("End-to-end row reconciliation (`340,249 → 335,647 → 316,981`), sensitivity grids (`896` vs `912` store-nights), independent trap comparisons (`1,133` vs `3,702` dups; `4,303` flipped refunds), manual stdout inspection of every CI/p-value, and live dashboard/PDF visual checks.", S["td"])],
        [Paragraph("<b>Where AI Was Wrong #1<br/>(Analytical Error)</b>", S["td"]),
         Paragraph("An initial back-of-the-envelope S1 estimate applied Control-arm variable CM (₹61.99) to <i>blended</i> Mumbai volume (`40.06 ord/sn`), predicting Mumbai would turn profitable (~+₹183/sn). Recomputing in SQL with actual Control demand (`36.70 ord/sn`) showed Mumbai stays at <b>−₹6,085.75 (−₹27.17/sn)</b> — ₹0.74/order short of breakeven.", S["td"])],
        [Paragraph("<b>Where AI Was Wrong #2<br/>(Code Logic Bug)</b>", S["td"]),
         Paragraph("In Bonus 2 v1, backtest selected <i>Seasonal Naive</i> (MAPE 3.91%), but `use_trend = \"Trend\" in best_model_name` silently refit <i>Mean+DOW</i> (`3,668/wk` = 8-wk avg) instead of W16 (`3,538/wk`), inflating the 4-wk forecast by +520 orders (`14,672` vs `14,152`). Caught by checking `29,343/8` and fixed.", S["td"])],
    ]
    els.append(styled_table(m7_rows, [38*mm, 146*mm], ["LEFT", "LEFT"], pad_v=2.8, pad_h=4))
    els.append(Spacer(1, 3))
    els.append(Paragraph("Bonus 3 (Interactive 'Ask the Data' chat tab) is deployed live inside the Streamlit dashboard.", S["small"]))

    out = REPORT_DIR / "Zippto_Night_Owl_Report.pdf"
    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_Y,
        bottomMargin=10.5 * mm,
        title="Zippto Night Owl — Full Analysis Report",
    )
    doc.build(els, onLaterPages=lambda c, d: footer_cb(c, d, "Zippto Night Owl — Full Analysis Report  |  23 Dec 2026"))
    print(f"SAVED: {out} ({out.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    build_standalone_cfo_pdf()
    build_full_report_pdf()
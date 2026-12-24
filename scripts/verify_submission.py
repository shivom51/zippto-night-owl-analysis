from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "dashboard" / "data"
REPORT = ROOT / "report"


def to_bool(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.lower().isin(["true", "t", "1", "yes"])


def check(label: str, actual, expected, tol: float = 0.0) -> None:
    if isinstance(expected, float):
        ok = abs(float(actual) - expected) <= tol
        detail = f"{actual:.2f} vs {expected:.2f}"
    else:
        ok = actual == expected
        detail = f"{actual} vs {expected}"
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {label}: {detail}")
    if not ok:
        raise AssertionError(f"{label} mismatch -> {detail}")


wc = pd.read_csv(DATA / "weekly_city_band.csv")
wc["is_night"] = to_bool(wc["is_night"])
wc["is_since_launch"] = to_bool(wc["is_since_launch"])

sn = pd.read_csv(DATA / "store_nights.csv")
exp = pd.read_csv(DATA / "exp_city_summary.csv")
b2 = pd.read_csv(REPORT / "bonus2_forecast_w17_w20.csv")

post = wc[wc["is_since_launch"]]
post_n = post[post["is_night"]]
post_d = post[~post["is_night"]]

# 1. Core counts & KPIs
check("Q1 Total delivered orders (W1-W16)", int(wc["orders"].sum()), 316981)
check("Post-launch delivered orders (W9-W16)", int(post["orders"].sum()), 173726)
check("Post-launch night orders", int(post_n["orders"].sum()), 29343)
check("Q3 Night order share (%)", 100.0 * post_n["orders"].sum() / post["orders"].sum(), 16.89, tol=0.01)
check("Q4 Night AOV (INR)", post_n["gross_gmv"].sum() / post_n["orders"].sum(), 475.08, tol=0.02)
check("Q5 Night On-Time (%)", 100.0 * post_n["on_time_orders"].sum() / post_n["orders"].sum(), 80.31, tol=0.02)
check("Q9 Night Refund GMV (%)", 100.0 * post_n["refund_gmv"].sum() / post_n["gross_gmv"].sum(), 2.72, tol=0.02)

# 2. Store-nights & CM reconciliation
check("Store-nights rows (16 stores x 56 nights)", len(sn), 896)
fixed_cost = float(sn["fixed_night_store_cost"].sum())
check("Total fixed night store cost (INR)", fixed_cost, 2060800.0, tol=0.01)
night_cm_tot = float(
    post_n["net_revenue"].sum()
    - post_n["rider_cost"].sum()
    - post_n["packaging_cost"].sum()
    - fixed_cost
)
check("Q6 Total Night CM (INR)", night_cm_tot, -631513.43, tol=0.50)
check("Q6 Night CM / order (INR)", night_cm_tot / post_n["orders"].sum(), -21.52, tol=0.02)
day_cm_ord = float(
    post_d["net_revenue"].sum()
    - post_d["rider_cost"].sum()
    - post_d["packaging_cost"].sum()
) / post_d["orders"].sum()
check("Q6 Day CM / order (INR)", day_cm_ord, 97.17, tol=0.02)

# 3. Experiment & forecast checks
check("Experiment users (ITT)", int(exp["users"].sum()), 42000)
check("Unique night buyers", int(exp["night_buyers"].sum()), 8968)
check("Bonus 2 Forecast total (W17-W20)", int(round(b2["forecast_orders"].sum())), 14152)

# 4. Required deliverable files exist
required = [
    "dashboard/app.py",
    "dashboard/requirements.txt",
    "report/Zippto_Night_Owl_Report.pdf",
    "report/Zippto_Night_Owl_CFO_Memo_1Page.pdf",
    "report/answer_table.md",
    "report/ai_judgment.md",
    "sql/01_clean_m1.sql",
    "sql/02_metrics_m2.sql",
]
for rel in required:
    check(f"File exists: {rel}", (ROOT / rel).exists(), True)

print("\nALL SUBMISSION RECONCILIATION CHECKS PASSED!")
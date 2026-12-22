import os
import re
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 240)
pd.set_option("display.max_colwidth", 70)

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)

engine = create_engine(db_url)
lines = []


def log(msg=""):
    print(msg)
    lines.append(str(msg))


def query_df(conn, sql_str):
    res = conn.execute(text(sql_str))
    return pd.DataFrame(res.fetchall(), columns=list(res.keys()))


def mask_pattern(val):
    if pd.isna(val):
        return "<NULL>"
    return re.sub(r"\d", "9", str(val).strip())


tables = [
    "orders",
    "customers",
    "stores",
    "riders",
    "experiment_assignment",
    "cost_rider_by_hour",
    "cost_sheet",
]

dfs = {}
with engine.connect() as conn:
    log("=" * 70)
    log("TABLE OVERVIEW (raw schema)")
    log("=" * 70)
    for tbl in tables:
        df = query_df(conn, f'SELECT * FROM raw."{tbl}"')
        dfs[tbl] = df
        log(f"\n--- raw.{tbl} | shape: {df.shape[0]:,} rows x {df.shape[1]} cols ---")
        log(f"Columns: {list(df.columns)}")
        log("Null counts:")
        log(df.isna().sum().to_string())
        log(f"Exact full-row duplicates: {df.duplicated().sum():,}")

        if tbl in ("stores", "cost_rider_by_hour", "cost_sheet"):
            log("ALL rows:")
            log(df.to_string(index=False))
        elif tbl != "orders":
            log("Sample rows:")
            log(df.head(5).to_string(index=False))
            for col in df.columns:
                if df[col].nunique(dropna=True) <= 30:
                    log(f"  Distinct '{col}': {df[col].value_counts(dropna=False).to_dict()}")

orders = dfs["orders"]
customers = dfs["customers"]
stores = dfs["stores"]
exp = dfs["experiment_assignment"]

log("\n" + "=" * 70)
log("DEEP PROFILE: raw.orders")
log("=" * 70)
log("\nFirst 5 rows:")
log(orders.head(5).to_string(index=False))

log("\nColumn summary (nulls, blanks, unique):")
for col in orders.columns:
    s = orders[col]
    nulls = int(s.isna().sum())
    blanks = int((s.dropna().astype(str).str.strip() == "").sum())
    uniq = int(s.nunique(dropna=True))
    log(f"  {col:28s} | nulls={nulls:7,d} | blanks={blanks:6,d} | unique={uniq:8,d}")

log("\nLow-cardinality columns (unique <= 40):")
for col in orders.columns:
    if orders[col].nunique(dropna=True) <= 40:
        log(f"\n  [{col}]")
        log(orders[col].value_counts(dropna=False).to_string())

# 1. Timestamp format mix + cross-tab with source_system
ts_cols = [c for c in orders.columns if any(k in c.lower() for k in ["time", "ts", "date", "_at"])]
log(f"\nTimestamp-like columns: {ts_cols}")
for col in ts_cols:
    non_null = orders[col].dropna().astype(str)
    patterns = non_null.map(mask_pattern).value_counts().head(15)
    log(f"\n  Patterns in [{col}]:")
    for pat, cnt in patterns.items():
        sample = non_null[non_null.map(mask_pattern) == pat].iloc[0]
        log(f"    {cnt:8,d} | {pat:35s} | sample: {sample}")
    if "source_system" in orders.columns:
        log(f"\n  Cross-tab: source_system vs [{col}] pattern:")
        pat_series = orders[col].map(mask_pattern)
        ct = pd.crosstab(orders["source_system"].fillna("<NULL>"), pat_series)
        log(ct.to_string())
        log(f"  Sample [{col}] per source_system:")
        for src, grp in orders.groupby(orders["source_system"].fillna("<NULL>")):
            log(f"    {src}: {grp[col].dropna().head(3).tolist()}")

# 2. Duplicate order_id & refund linkage
id_cols = [c for c in orders.columns if "order" in c.lower() and "id" in c.lower()]
log(f"\nOrder ID columns: {id_cols}")
for col in id_cols:
    s_str = orders[col].dropna().astype(str)
    dup_mask = orders[col].duplicated(keep=False) & orders[col].notna()
    dup_ids = orders.loc[dup_mask, col]
    log(f"  [{col}] total rows in dup-ID groups: {int(dup_mask.sum()):,} | unique dup IDs: {dup_ids.nunique():,}")
    if dup_mask.any():
        log(f"  [{col}] exact full-row duplicates inside dup IDs: {int(orders.loc[dup_mask].duplicated().sum()):,}")
        sample_ids = dup_ids.dropna().unique()[:3]
        log(f"  Sample duplicate rows for {list(sample_ids)}:")
        log(orders[orders[col].isin(sample_ids)].sort_values(col).to_string(index=False))

    r_mask = s_str.str.contains(r"-R\b", regex=True, case=False)
    r_idx = r_mask[r_mask].index
    log(f"  [{col}] '-R' suffix rows: {len(r_idx):,}")
    if len(r_idx) > 0:
        log(orders.loc[r_idx].head(5).to_string(index=False))

if "status" in orders.columns and id_cols:
    oid = id_cols[0]
    log("\nStatus breakdown for duplicate-ID rows:")
    dup_mask = orders[oid].duplicated(keep=False) & orders[oid].notna()
    log(orders.loc[dup_mask, "status"].value_counts(dropna=False).to_string())
    ref_df = orders[orders["status"].astype(str).str.upper().str.contains("REFUND", na=False)]
    log(f"\nRefund status rows: {len(ref_df):,}")
    if len(ref_df) > 0:
        log("Sample refund rows:")
        log(ref_df.head(5).to_string(index=False))
        base_ids = set(orders.loc[orders["status"].astype(str).str.upper() == "DELIVERED", oid].dropna().astype(str))
        ref_ids = ref_df[oid].dropna().astype(str)
        exact_match = int(ref_ids.isin(base_ids).sum())
        strip_r_match = int(ref_ids.str.replace(r"-R$", "", regex=True).isin(base_ids).sum())
        log(f"  Refund order_id exact match in DELIVERED: {exact_match:,} / {len(ref_df):,}")
        log(f"  Refund order_id match after stripping '-R': {strip_r_match:,} / {len(ref_df):,}")
        log("  Refund rows vs source_system:")
        if "source_system" in orders.columns:
            log(ref_df["source_system"].value_counts(dropna=False).to_string())

# 3. Test order scan across text columns
log("\nTest/dummy/internal order scan:")
for col in orders.columns:
    if pd.api.types.is_string_dtype(orders[col]) or orders[col].dtype == "object":
        s_str = orders[col].dropna().astype(str)
        m = s_str.str.contains(r"test|dummy|demo|sandbox|fake|internal|^qa[-_]", regex=True, case=False)
        if m.any():
            matched_vals = s_str[m].value_counts().head(10).to_dict()
            log(f"  [{col}] matches={int(m.sum()):,} | top values: {matched_vals}")

# 4. Check customer / experiment / store key integrity
log("\nCross-table key checks:")
for key in ["customer_id", "store_id", "rider_id"]:
    if key in orders.columns:
        o_keys = set(orders[key].dropna().astype(str))
        log(f"  orders distinct {key}: {len(o_keys):,}")
        if key == "customer_id" and key in customers.columns:
            c_keys = set(customers[key].dropna().astype(str))
            log(f"    customers distinct {key}: {len(c_keys):,} | orders missing in customers: {len(o_keys - c_keys):,}")
            if key in exp.columns:
                e_keys = set(exp[key].dropna().astype(str))
                log(f"    experiment_assignment distinct {key}: {len(e_keys):,} | unique rows: {len(exp):,} | customers missing in exp: {len(c_keys - e_keys):,}")
        if key == "store_id" and key in stores.columns:
            s_keys = set(stores[key].dropna().astype(str))
            log(f"    stores distinct {key}: {len(s_keys):,} | orders missing in stores: {len(o_keys - s_keys):,}")

# 5. Numeric sanity check
num_hints = ["amt", "amount", "price", "value", "rev", "fee", "discount", "total", "gmv", "qty", "min", "sec", "dist", "cost", "tax", "tip", "rating", "sla"]
num_cols = [c for c in orders.columns if any(k in c.lower() for k in num_hints)]
log(f"\nNumeric-like columns check: {num_cols}")
for col in num_cols:
    num = pd.to_numeric(orders[col], errors="coerce")
    raw_non_null = int(orders[col].notna().sum())
    bad_cast = int(raw_non_null - num.notna().sum())
    neg = int((num < 0).sum())
    zero = int((num == 0).sum())
    log(f"  {col:28s} | min={num.min()} | max={num.max()} | neg={neg:,} | zero={zero:,} | non_num={bad_cast:,}")

# 6. Status-wise null matrix
status_cols = [c for c in orders.columns if "status" in c.lower()]
for col in status_cols:
    log(f"\nNull counts grouped by [{col}]:")
    grp = orders.isna().groupby(orders[col].fillna("<NULL>")).sum()
    log(grp.to_string())

Path("report").mkdir(exist_ok=True)
out_path = Path("report/m1_raw_profile.txt")
out_path.write_text("\n".join(lines), encoding="utf-8")
log(f"\nSaved full profile report to: {out_path}")
import json
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

load_dotenv()

db_url = URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "zippto_db"),
)

engine = create_engine(db_url)
raw_dir = Path("data/raw")

with engine.begin() as conn:
    conn.execute(text("CREATE SCHEMA IF NOT EXISTS raw;"))
    conn.execute(text("CREATE SCHEMA IF NOT EXISTS clean;"))

csv_tables = {
    "orders": ("orders.csv", True),
    "customers": ("customers.csv", False),
    "stores": ("stores.csv", False),
    "riders": ("riders.csv", False),
    "experiment_assignment": ("experiment_assignment.csv", False),
    "cost_rider_by_hour": ("cost_rider_by_hour.csv", False),
}

for table_name, (filename, force_str) in csv_tables.items():
    path = raw_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    if force_str:
        df = pd.read_csv(path, dtype=str, low_memory=False)
        df.to_sql(
            table_name,
            engine,
            schema="raw",
            if_exists="replace",
            index=False,
            chunksize=50000,
        )
    else:
        df = pd.read_csv(path, low_memory=False)
        df.to_sql(
            table_name,
            engine,
            schema="raw",
            if_exists="replace",
            index=False,
        )

    print(f"Loaded raw.{table_name}: {len(df):,} rows")

with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
    cs = json.load(f)

pd.DataFrame([cs]).to_sql(
    "cost_sheet",
    engine,
    schema="raw",
    if_exists="replace",
    index=False,
)
print("Loaded raw.cost_sheet: 1 row")
print("ALL RAW FILES LOADED SUCCESSFULLY.")
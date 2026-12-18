"""Pull every table from the three schemas into data/*.parquet once.

The pipeline only ever reads that cache, so runs are reproducible and do not hit
the database. Usage: python -m src.db
"""
import os
import sys

import pandas as pd
from dotenv import load_dotenv

from . import config

SCHEMAS = ("t3_intake", "t4_bugs", "train_labels")


def connect():
    import psycopg

    load_dotenv(config.ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL not set. Copy .env.example to .env and fill it in.")
    return psycopg.connect(url, connect_timeout=15)


def _path(schema: str, table: str):
    return config.DATA / f"{schema}.{table}.parquet"


def pull_all() -> None:
    config.DATA.mkdir(exist_ok=True)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "select table_schema, table_name from information_schema.tables "
            "where table_schema = any(%s) order by 1, 2",
            (list(SCHEMAS),),
        )
        for schema, table in cur.fetchall():
            cur.execute(f'select * from "{schema}"."{table}"')
            cols = [d.name for d in cur.description]
            df = pd.DataFrame(cur.fetchall(), columns=cols)
            try:
                df.to_parquet(_path(schema, table), index=False)
            except Exception:  # odd column types (json, uuid): stringify and retry
                for c in df.columns:
                    if df[c].dtype == object:
                        df[c] = df[c].map(lambda v: None if v is None else str(v))
                df.to_parquet(_path(schema, table), index=False)
            print(f"{schema}.{table}: {len(df)} rows, columns={cols}")


def load(schema: str, table: str) -> pd.DataFrame:
    p = _path(schema, table)
    if not p.exists():
        raise FileNotFoundError(f"{p} missing. Run `make pull` first.")
    return pd.read_parquet(p)


if __name__ == "__main__":
    pull_all()

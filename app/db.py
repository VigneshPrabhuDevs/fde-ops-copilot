import os
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://fde_user:fde_pass@db:5432/fde_ops",
)


def check_db_health() -> dict:
    with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=3) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database() AS db, version() AS pg_version;")
            info = cur.fetchone()
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('ingested_records', 'quarantined_records')
                ORDER BY table_name;
                """
            )
            tables = [row["table_name"] for row in cur.fetchall()]
    return {
        "database": info["db"],
        "tables_ready": tables,
    }

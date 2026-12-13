"""Initialize the schema and apply SQL migrations to the demo database."""

import os
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]


def main():
    files = [
        ROOT / "services/api/schema.sql",
        *sorted((ROOT / "services/api/migrations").glob("*.sql")),
    ]

    with psycopg.connect(
        os.environ["DATABASE_URL"],
        autocommit=True,
    ) as conn:
        for path in files:
            print(f"Applying {path.relative_to(ROOT)}", flush=True)
            conn.execute(path.read_text(encoding="utf-8"))

    print("Database initialization complete.", flush=True)


if __name__ == "__main__":
    main()

import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "food_search.db"


def migrate():
    conn = sqlite3.connect(DB_PATH)

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        version = 1

        already_applied = conn.execute(
            "SELECT version FROM schema_migrations WHERE version = ?",
            (version,)
        ).fetchone()

        if already_applied:
            print("Migration 001 already applied.")
            return

        conn.executescript("""
            CREATE INDEX IF NOT EXISTS idx_items_outlet
            ON menu_items(outlet_id);

            CREATE INDEX IF NOT EXISTS idx_items_category
            ON menu_items(category);

            CREATE INDEX IF NOT EXISTS idx_items_price
            ON menu_items(price_paise);

            CREATE INDEX IF NOT EXISTS idx_items_sort
            ON menu_items(created_at, id);
        """)

        conn.execute(
            """
            INSERT INTO schema_migrations (version, description)
            VALUES (?, ?)
            """,
            (version, "Add menu item search indexes")
        )

        conn.commit()
        print("Migration 001 applied successfully.")

    finally:
        conn.close()


if __name__ == "__main__":
    migrate()

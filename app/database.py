import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "food_search.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db():
    conn = get_connection()

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS outlets (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        city TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS menu_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        outlet_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        description TEXT NOT NULL,
        category TEXT NOT NULL,
        price_paise INTEGER NOT NULL CHECK(price_paise >= 0),
        is_vegetarian INTEGER NOT NULL DEFAULT 0,
        is_available INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(outlet_id) REFERENCES outlets(id)
    );

    CREATE INDEX IF NOT EXISTS idx_items_outlet
    ON menu_items(outlet_id);

    CREATE INDEX IF NOT EXISTS idx_items_category
    ON menu_items(category);

    CREATE INDEX IF NOT EXISTS idx_items_price
    ON menu_items(price_paise);

    CREATE INDEX IF NOT EXISTS idx_items_sort
    ON menu_items(created_at, id);

    CREATE TABLE IF NOT EXISTS idempotency_keys (
        key TEXT PRIMARY KEY,
        response_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE VIRTUAL TABLE IF NOT EXISTS menu_search
    USING fts5(name, description, category, content='menu_items',
               content_rowid='id');

    CREATE TRIGGER IF NOT EXISTS menu_items_ai AFTER INSERT ON menu_items BEGIN
        INSERT INTO menu_search(rowid, name, description, category)
        VALUES (new.id, new.name, new.description, new.category);
    END;

    CREATE TRIGGER IF NOT EXISTS menu_items_ad AFTER DELETE ON menu_items BEGIN
        INSERT INTO menu_search(menu_search, rowid, name, description, category)
        VALUES ('delete', old.id, old.name, old.description, old.category);
    END;

    CREATE TRIGGER IF NOT EXISTS menu_items_au
    AFTER UPDATE ON menu_items BEGIN
        INSERT INTO menu_search(menu_search, rowid, name, description, category)
        VALUES ('delete', old.id, old.name, old.description, old.category);
        INSERT INTO menu_search(rowid, name, description, category)
        VALUES (new.id, new.name, new.description, new.category);
    END;
    """)

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database and indexes created successfully.")

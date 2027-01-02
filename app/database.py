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

    # Ensure a fresh Render instance has searchable demo data.
    outlet_rows = [
        ("Spice Route Kitchen", "Vadodara"),
        ("Urban Tadka", "Ahmedabad"),
        ("Fresh Bowl Co", "Surat"),
        ("The Curry Hub", "Mumbai"),
        ("Wok Express", "Pune"),
        ("Dosa Junction", "Bengaluru"),
        ("Punjab Grill House", "Delhi"),
        ("Green Leaf Kitchen", "Indore"),
        ("Rice & Spice", "Hyderabad"),
        ("Coastal Bites", "Chennai"),
        ("Royal Biryani", "Jaipur"),
        ("Street Food Studio", "Nashik"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO outlets(name, city) VALUES (?, ?)",
        outlet_rows
    )

    item_count = conn.execute(
        "SELECT COUNT(*) FROM menu_items"
    ).fetchone()[0]

    if item_count == 0:
        outlet_ids = [
            row[0] for row in conn.execute(
                "SELECT id FROM outlets ORDER BY id LIMIT 12"
            )
        ]
        dishes = [
            ("Paneer Butter Masala", "Creamy tomato gravy with paneer", "Indian", 22000, 1),
            ("Veg Biryani", "Fragrant rice with vegetables and spices", "Rice", 18000, 1),
            ("Chicken Biryani", "Traditional chicken rice with spices", "Rice", 26000, 0),
            ("Masala Dosa", "Crispy dosa with potato filling", "South Indian", 12000, 1),
            ("Margherita Pizza", "Classic pizza with cheese and tomato", "Pizza", 25000, 1),
            ("Veg Hakka Noodles", "Stir fried noodles with vegetables", "Chinese", 16000, 1),
            ("Chicken Burger", "Grilled chicken burger with sauce", "Fast Food", 19000, 0),
            ("Dal Makhani", "Slow cooked black lentils", "Indian", 17000, 1),
            ("Farmhouse Pizza", "Pizza topped with fresh vegetables", "Pizza", 29000, 1),
            ("Chole Bhature", "Spiced chickpeas with fried bread", "North Indian", 15000, 1),
            ("Veg Fried Rice", "Rice tossed with vegetables", "Chinese", 14000, 1),
            ("Chicken Tikka", "Grilled chicken with Indian spices", "Indian", 24000, 0),
        ]
        sample_items = [
            (outlet_ids[index], *dish)
            for index, dish in enumerate(dishes)
        ]
        conn.executemany(
            """
            INSERT INTO menu_items
            (outlet_id, name, description, category, price_paise, is_vegetarian)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            sample_items
        )
    else:
        # Rebuild the external-content FTS index for existing databases.
        conn.execute("INSERT INTO menu_search(menu_search) VALUES ('rebuild')")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database and indexes created successfully.")

import random
from app.database import get_connection, init_db

random.seed(42)

OUTLETS = [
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

DISHES = [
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

def seed():
    init_db()
    conn = get_connection()

    conn.executemany(
        "INSERT OR IGNORE INTO outlets(name, city) VALUES (?, ?)",
        OUTLETS
    )

    existing = conn.execute(
        "SELECT COUNT(*) FROM menu_items"
    ).fetchone()[0]

    target = 100000
    remaining = max(0, target - existing)

    print("Existing menu records:", existing)
    print("Generating records:", remaining)

    outlet_ids = [
        row[0] for row in conn.execute("SELECT id FROM outlets ORDER BY id")
    ]

    batch = []

    for i in range(remaining):
        dish = random.choice(DISHES)
        outlet_id = random.choice(outlet_ids)
        variation = i + existing + 1

        batch.append((
            outlet_id,
            dish[0] + f" Special {variation}",
            dish[1],
            dish[2],
            dish[3] + random.randint(-2000, 3000),
            dish[4],
            random.choice([0, 1, 1, 1])
        ))

        if len(batch) >= 5000:
            conn.executemany("""
                INSERT INTO menu_items
                (outlet_id, name, description, category,
                 price_paise, is_vegetarian, is_available)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, batch)
            conn.commit()
            batch.clear()
            print("Generated:", min(i + 1, remaining), "of", remaining)

    if batch:
        conn.executemany("""
            INSERT INTO menu_items
            (outlet_id, name, description, category,
             price_paise, is_vegetarian, is_available)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, batch)
        conn.commit()

    total = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]
    outlets = conn.execute("SELECT COUNT(*) FROM outlets").fetchone()[0]

    print("Total outlets:", outlets)
    print("Total menu records:", total)

    conn.close()

if __name__ == "__main__":
    seed()

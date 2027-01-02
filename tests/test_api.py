import sqlite3

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_food_search.db"

    def test_connection():
        conn = sqlite3.connect(db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    conn = test_connection()

    conn.executescript("""
        CREATE TABLE outlets (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE menu_items (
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

        CREATE TABLE idempotency_keys (
            key TEXT PRIMARY KEY,
            response_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE VIRTUAL TABLE menu_search
        USING fts5(name, description, category);

        INSERT INTO outlets (id, name, city) VALUES
        (1, 'Test Kitchen One', 'Vadodara'),
        (2, 'Test Kitchen Two', 'Ahmedabad');

        INSERT INTO menu_items
        (id, outlet_id, name, description, category,
         price_paise, is_vegetarian, is_available)
        VALUES
        (1, 1, 'Paneer Tikka', 'Grilled paneer', 'Indian', 10000, 1, 1),
        (2, 1, 'Paneer Roll', 'Paneer wrap', 'Indian', 12000, 1, 1),
        (3, 2, 'Hakka Noodles', 'Chinese noodles', 'Chinese', 9000, 1, 1),
        (4, 2, 'Fried Rice', 'Vegetable rice', 'Chinese', 11000, 1, 1),
        (5, 1, 'Paneer Curry', 'Curry with paneer', 'Indian', 15000, 1, 1);

        INSERT INTO menu_search(rowid, name, description, category)
        SELECT id, name, description, category FROM menu_items;
    """)

    conn.commit()
    conn.close()

    monkeypatch.setattr(main, "get_connection", test_connection)
    monkeypatch.setattr(main, "init_db", lambda: None)

    with TestClient(main.app) as test_client:
        test_client.headers.update({
            "Authorization": "Bearer demo-food-token"
        })
        yield test_client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_public_outlets_without_authentication():
    with TestClient(main.app) as test_client:
        response = test_client.get("/outlets")
        assert response.status_code == 200
        assert response.json()["count"] == 2


def test_public_search_without_authentication():
    with TestClient(main.app) as test_client:
        response = test_client.get("/search?q=Paneer")
        assert response.status_code == 200
        assert response.json()["count"] == 3


def test_admin_endpoint_still_requires_authentication():
    with TestClient(main.app) as test_client:
        response = test_client.get("/admin/query-plan")
        assert response.status_code in (401, 403)


def test_list_outlets(client):
    response = client.get("/outlets")
    assert response.status_code == 200
    assert response.json()["count"] == 2


def test_category_filter(client):
    response = client.get("/search?category=Chinese&limit=10")
    assert response.status_code == 200
    assert response.json()["count"] == 2
    assert all(
        item["category"] == "Chinese"
        for item in response.json()["results"]
    )


def test_full_text_search(client):
    response = client.get("/search?q=Paneer&limit=10")
    assert response.status_code == 200
    assert response.json()["count"] == 3


def test_cursor_pagination(client):
    first = client.get("/search?category=Indian&limit=2")
    assert first.status_code == 200

    first_data = first.json()
    assert len(first_data["results"]) == 2
    assert first_data["next_cursor"] is not None

    second = client.get(
        "/search",
        params={
            "category": "Indian",
            "limit": 2,
            "cursor": first_data["next_cursor"]
        }
    )

    assert second.status_code == 200
    second_data = second.json()

    first_ids = {item["id"] for item in first_data["results"]}
    second_ids = {item["id"] for item in second_data["results"]}

    assert first_ids.isdisjoint(second_ids)
    assert len(second_data["results"]) == 1


def test_price_sorting(client):
    response = client.get("/search?sort=price_asc&limit=10")
    assert response.status_code == 200

    prices = [
        item["price_paise"]
        for item in response.json()["results"]
    ]

    assert prices == sorted(prices)


def test_invalid_cursor(client):
    response = client.get("/search?cursor=invalid-cursor")
    assert response.status_code == 400


def test_invalid_price_range(client):
    response = client.get(
        "/search?min_price=20000&max_price=10000"
    )
    assert response.status_code == 422


def test_idempotency_retry(client):
    payload = {
        "outlet_id": 1,
        "name": "Retry Test Dish",
        "description": "Testing safe retries",
        "category": "Test",
        "price_paise": 15000,
        "is_vegetarian": True
    }

    headers = {"Idempotency-Key": "pytest-retry-key-001"}

    first = client.post(
        "/menu-items",
        json=payload,
        headers=headers
    )

    second = client.post(
        "/menu-items",
        json=payload,
        headers=headers
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    conn = main.get_connection()
    count = conn.execute(
        "SELECT COUNT(*) FROM menu_items WHERE name=?",
        ("Retry Test Dish",)
    ).fetchone()[0]
    conn.close()

    assert count == 1


def test_idempotency_conflict(client):
    headers = {"Idempotency-Key": "pytest-conflict-key-001"}

    first_payload = {
        "outlet_id": 1,
        "name": "First Dish",
        "description": "First request",
        "category": "Test",
        "price_paise": 10000,
        "is_vegetarian": True
    }

    second_payload = {
        **first_payload,
        "name": "Different Dish"
    }

    first = client.post(
        "/menu-items",
        json=first_payload,
        headers=headers
    )

    second = client.post(
        "/menu-items",
        json=second_payload,
        headers=headers
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_invalid_outlet(client):
    payload = {
        "outlet_id": 999,
        "name": "Unknown Outlet Dish",
        "description": "Testing invalid outlet",
        "category": "Test",
        "price_paise": 10000,
        "is_vegetarian": True
    }

    response = client.post(
        "/menu-items",
        json=payload,
        headers={"Idempotency-Key": "pytest-outlet-key-001"}
    )

    assert response.status_code == 404



def test_search_handles_punctuation_without_fts_error(client):
    response = client.get("/search?q=Paneer%20%26%20Tikka")
    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_search_handles_partial_words(client):
    response = client.get("/search?q=pane")
    assert response.status_code == 200
    assert response.json()["count"] == 3


def test_homepage_serves_search_ui(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "searchFood()" in response.text


import os
import json
import base64
import sqlite3
import re
from typing import Optional

from fastapi import (
    FastAPI,
    HTTPException,
    Header,
    Depends,
    Query
)
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.database import get_connection, init_db


app = FastAPI(
    title="Food & Beverage Search API",
    version="1.0.0",
    description=(
        "Search API for 12 cloud-kitchen outlets "
        "and 100,000+ menu records."
    )
)

security = HTTPBearer()
API_TOKEN = os.getenv("FOOD_API_TOKEN", "demo-food-token")


@app.on_event("startup")
def startup():
    init_db()


def authenticate(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials.credentials != API_TOKEN:
        raise HTTPException(
            status_code=401,
            detail={
                "error": "unauthorized",
                "message": "Invalid API token"
            }
        )
    return credentials.credentials


class MenuCreate(BaseModel):
    outlet_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(min_length=2, max_length=500)
    category: str = Field(min_length=2, max_length=80)
    price_paise: int = Field(ge=0)
    is_vegetarian: bool = False


def encode_cursor(value):
    raw = json.dumps(value).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def decode_cursor(value):
    try:
        decoded = base64.urlsafe_b64decode(value.encode("utf-8"))
        data = json.loads(decoded)

        if not isinstance(data, dict):
            raise ValueError("Invalid cursor")

        if not all(key in data for key in ("sort", "value", "id")):
            raise ValueError("Missing cursor fields")

        return data

    except Exception:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "invalid_cursor",
                "message": "Invalid cursor"
            }
        )


@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/outlets")
def list_outlets():
    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT id, name, city
            FROM outlets
            WHERE is_active=1
            ORDER BY id ASC
            """
        ).fetchall()

        return {
            "count": len(rows),
            "outlets": [dict(row) for row in rows]
        }

    finally:
        conn.close()


@app.get("/search")
def search_menu(
    q: Optional[str] = None,
    outlet_id: Optional[int] = Query(default=None, gt=0),
    category: Optional[str] = None,
    vegetarian: Optional[bool] = None,
    min_price: Optional[int] = Query(default=None, ge=0),
    max_price: Optional[int] = Query(default=None, ge=0),
    sort: str = Query(default="id_asc"),
    limit: int = Query(default=20, ge=1, le=100),
    cursor: Optional[str] = None
):
    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise HTTPException(
            status_code=422,
            detail={
                "error": "invalid_price_range",
                "message": "min_price cannot exceed max_price"
            }
        )

    sort_options = {
        "id_asc": ("m.id ASC", "id", "asc"),
        "id_desc": ("m.id DESC", "id", "desc"),
        "price_asc": (
            "m.price_paise ASC, m.id ASC",
            "price_paise",
            "asc"
        ),
        "price_desc": (
            "m.price_paise DESC, m.id DESC",
            "price_paise",
            "desc"
        )
    }

    if sort not in sort_options:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "invalid_sort",
                "message": "Unsupported sort option"
            }
        )

    order_sql, sort_field, direction = sort_options[sort]

    conn = get_connection()

    try:
        conditions = ["m.is_available=1"]
        params = []

        if q:
            # Treat user input as plain words, not raw FTS5 syntax.
            # This prevents punctuation/quotes from causing MATCH syntax errors.
            terms = re.findall(r"[\\w]+", q, flags=re.UNICODE)
            if not terms:
                return {
                    "count": 0,
                    "limit": limit,
                    "next_cursor": None,
                    "results": []
                }
            fts_query = " AND ".join(
                '"' + term.replace('"', '""') + '"*'
                for term in terms
            )
            conditions.append(
                """
                m.id IN (
                    SELECT rowid
                    FROM menu_search
                    WHERE menu_search MATCH ?
                )
                """
            )
            params.append(fts_query)

        if outlet_id is not None:
            conditions.append("m.outlet_id=?")
            params.append(outlet_id)

        if category:
            conditions.append("m.category=?")
            params.append(category)

        if vegetarian is not None:
            conditions.append("m.is_vegetarian=?")
            params.append(int(vegetarian))

        if min_price is not None:
            conditions.append("m.price_paise>=?")
            params.append(min_price)

        if max_price is not None:
            conditions.append("m.price_paise<=?")
            params.append(max_price)

        if cursor:
            data = decode_cursor(cursor)

            if data.get("sort") != sort:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error": "cursor_mismatch",
                        "message": "Cursor sort does not match request"
                    }
                )

            last_value = data["value"]
            last_id = data["id"]

            if sort in ("id_asc", "id_desc"):
                operator = ">" if direction == "asc" else "<"
                conditions.append(f"m.id {operator} ?")
                params.append(last_id)

            elif direction == "asc":
                conditions.append(
                    """
                    (
                        m.price_paise > ?
                        OR (
                            m.price_paise = ?
                            AND m.id > ?
                        )
                    )
                    """
                )
                params.extend([
                    last_value,
                    last_value,
                    last_id
                ])

            else:
                conditions.append(
                    """
                    (
                        m.price_paise < ?
                        OR (
                            m.price_paise = ?
                            AND m.id < ?
                        )
                    )
                    """
                )
                params.extend([
                    last_value,
                    last_value,
                    last_id
                ])

        where_sql = " AND ".join(conditions)

        rows = conn.execute(
            f"""
            SELECT
                m.id,
                m.outlet_id,
                o.name AS outlet_name,
                m.name,
                m.description,
                m.category,
                m.price_paise,
                m.is_vegetarian
            FROM menu_items AS m
            JOIN outlets AS o
                ON o.id = m.outlet_id
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT ?
            """,
            params + [limit + 1]
        ).fetchall()

        has_more = len(rows) > limit
        results = [dict(row) for row in rows[:limit]]

        next_cursor = None

        if has_more and results:
            last = results[-1]

            next_cursor = encode_cursor({
                "sort": sort,
                "value": last[sort_field],
                "id": last["id"]
            })

        return {
            "count": len(results),
            "limit": limit,
            "next_cursor": next_cursor,
            "results": results
        }

    finally:
        conn.close()


@app.post("/menu-items", status_code=201)
def create_menu_item(
    item: MenuCreate,
    idempotency_key: str = Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=100
    ),
    user=Depends(authenticate)
):
    conn = get_connection()

    payload = item.model_dump()
    payload_json = json.dumps(payload, sort_keys=True)

    try:
        conn.execute("BEGIN IMMEDIATE")

        existing = conn.execute(
            """
            SELECT response_json
            FROM idempotency_keys
            WHERE key=?
            """,
            (idempotency_key,)
        ).fetchone()

        if existing:
            saved = json.loads(existing["response_json"])

            if saved["request"] != payload_json:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "error": "idempotency_conflict",
                        "message": (
                            "Key was already used with different data"
                        )
                    }
                )

            conn.commit()
            return saved["response"]

        outlet = conn.execute(
            """
            SELECT id
            FROM outlets
            WHERE id=? AND is_active=1
            """,
            (item.outlet_id,)
        ).fetchone()

        if not outlet:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": "outlet_not_found",
                    "message": "Outlet not found"
                }
            )

        result = conn.execute(
            """
            INSERT INTO menu_items (
                outlet_id,
                name,
                description,
                category,
                price_paise,
                is_vegetarian
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                item.outlet_id,
                item.name,
                item.description,
                item.category,
                item.price_paise,
                int(item.is_vegetarian)
            )
        )

        response = {
            "id": result.lastrowid,
            "message": "Menu item created"
        }

        conn.execute(
            """
            INSERT INTO idempotency_keys (key, response_json)
            VALUES (?, ?)
            """,
            (
                idempotency_key,
                json.dumps({
                    "request": payload_json,
                    "response": response
                })
            )
        )

        conn.commit()
        return response

    except HTTPException:
        conn.rollback()
        raise

    except sqlite3.Error:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail={
                "error": "database_error",
                "message": "Database operation failed"
            }
        )

    finally:
        conn.close()


@app.get("/admin/query-plan")
def query_plan(user=Depends(authenticate)):
    conn = get_connection()

    try:
        rows = conn.execute(
            """
            EXPLAIN QUERY PLAN
            SELECT id, name, price_paise
            FROM menu_items
            WHERE category=?
            ORDER BY id
            LIMIT 20
            """,
            ("Indian",)
        ).fetchall()

        return {
            "query_plan": [dict(row) for row in rows]
        }

    finally:
        conn.close()


@app.exception_handler(HTTPException)
async def custom_http_error(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail}
    )


import sqlite3
import os
from pathlib import Path
from typing import Iterable


DATABASE_PATH = Path(os.getenv(
    "DATABASE_PATH",
    str(Path(__file__).resolve().parent.parent / "data" / "jumia.db"),
))


def get_connection() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                url TEXT NOT NULL UNIQUE,
                parent_id INTEGER REFERENCES categories(id),
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price TEXT NOT NULL,
                price_value REAL,
                image_url TEXT,
                product_url TEXT,
                query TEXT,
                category_id INTEGER REFERENCES categories(id),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(name, price)
            )
            """
        )
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(products)")
        }
        if "category_id" not in columns:
            connection.execute(
                "ALTER TABLE products ADD COLUMN category_id INTEGER "
                "REFERENCES categories(id)"
            )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_products_name ON products(name)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_products_url ON products(product_url)"
        )


def upsert_categories(categories: Iterable[dict]) -> tuple[int, int]:
    inserted = 0
    updated = 0
    with get_connection() as connection:
        for category in categories:
            name = str(category.get("name", "")).strip()
            url = str(category.get("url", "")).strip()
            if not name or not url:
                continue

            existing = connection.execute(
                "SELECT id FROM categories WHERE url = ?", (url,)
            ).fetchone()
            parent_id = category.get("parent_id")
            if existing is None:
                connection.execute(
                    "INSERT INTO categories (name, url, parent_id) VALUES (?, ?, ?)",
                    (name, url, parent_id),
                )
                inserted += 1
            else:
                connection.execute(
                    """
                    UPDATE categories
                    SET name = ?, parent_id = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (name, parent_id, existing["id"]),
                )
                updated += 1
    return inserted, updated


def list_categories() -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT c.id, c.name, c.url, c.parent_id, c.updated_at,
                   COUNT(p.id) AS product_count
            FROM categories AS c
            LEFT JOIN products AS p ON p.category_id = c.id
            GROUP BY c.id
            ORDER BY c.name COLLATE NOCASE
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_category(category_id: int) -> dict | None:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT id, name, url, parent_id FROM categories WHERE id = ?",
            (category_id,),
        ).fetchone()
    return dict(row) if row else None


def parse_price(price: str) -> float | None:
    cleaned = price.replace("Dhs", "").replace("DH", "").replace("\xa0", "")
    cleaned = cleaned.replace(" ", "").replace(",", "")
    return float(cleaned) if cleaned else None


def upsert_products(
    products: Iterable[dict],
    query: str | None,
    category_id: int | None = None,
) -> tuple[int, int]:
    inserted = 0
    updated = 0
    with get_connection() as connection:
        for product in products:
            price = str(product.get("price", "")).strip()
            name = str(product.get("name", "")).strip()
            if not name:
                continue
            product_url = str(product.get("product url", "")).strip()
            image_url = str(product.get("img url", "")).strip()
            price_value = parse_price(price)
            existing = None
            if product_url:
                existing = connection.execute(
                    "SELECT id FROM products WHERE product_url = ? LIMIT 1",
                    (product_url,),
                ).fetchone()
            if existing is None:
                existing = connection.execute(
                    "SELECT id FROM products WHERE name = ? AND price = ?",
                    (name, price),
                ).fetchone()
            if existing is None:
                connection.execute(
                    """
                    INSERT INTO products
                        (name, price, price_value, image_url, product_url, query,
                         category_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        name,
                        price,
                        price_value,
                        image_url,
                        product_url,
                        query,
                        category_id,
                    ),
                )
                inserted += 1
            else:
                connection.execute(
                    """
                    UPDATE products
                    SET name = ?, price = ?, price_value = ?, image_url = ?,
                        product_url = ?, query = ?,
                        category_id = COALESCE(?, category_id)
                    WHERE id = ?
                    """,
                    (
                        name,
                        price,
                        price_value,
                        image_url,
                        product_url,
                        query,
                        category_id,
                        existing["id"],
                    ),
                )
                updated += 1
    return inserted, updated

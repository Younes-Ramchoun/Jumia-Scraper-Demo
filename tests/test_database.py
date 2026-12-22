import sqlite3

import app.database as database
from app.database import parse_price


def test_parse_price_with_decimal_separator() -> None:
    assert parse_price("1,599.00 Dhs") == 1599.0


def test_parse_price_without_currency() -> None:
    assert parse_price("8200") == 8200.0


def test_parse_empty_price() -> None:
    assert parse_price("") is None


def test_initialize_migrates_existing_products(tmp_path, monkeypatch) -> None:
    database_path = tmp_path / "legacy.db"
    monkeypatch.setattr(database, "DATABASE_PATH", database_path)
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price TEXT NOT NULL,
                price_value REAL,
                image_url TEXT,
                product_url TEXT,
                query TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(name, price)
            )
            """
        )
        connection.execute(
            "INSERT INTO products (name, price) VALUES (?, ?)",
            ("Produit existant", "10 Dhs"),
        )

    database.initialize_database()

    with database.get_connection() as connection:
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(products)")
        }
        product_count = connection.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

    assert "category_id" in columns
    assert product_count == 1


def test_categories_upsert_by_url(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "categories.db")
    database.initialize_database()

    inserted, updated = database.upsert_categories(
        [{"name": "Téléphones", "url": "https://www.jumia.ma/telephone/"}]
    )
    category_id = database.list_categories()[0]["id"]
    inserted_again, updated_again = database.upsert_categories(
        [{"name": "Téléphone et tablette", "url": "https://www.jumia.ma/telephone/"}]
    )

    assert (inserted, updated) == (1, 0)
    assert (inserted_again, updated_again) == (0, 1)
    assert database.list_categories()[0]["id"] == category_id
    assert database.list_categories()[0]["name"] == "Téléphone et tablette"


def test_product_url_upsert_tracks_category_and_price(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "products.db")
    database.initialize_database()
    category = {"name": "Télévision", "url": "https://www.jumia.ma/electronique/"}
    database.upsert_categories([category])
    category_id = database.list_categories()[0]["id"]
    product = {
        "name": "Smart TV",
        "price": "1,000 Dhs",
        "img url": "",
        "product url": "https://www.jumia.ma/smart-tv-1.html",
    }

    assert database.upsert_products([product], "LG", category_id) == (1, 0)
    product["price"] = "900 Dhs"
    assert database.upsert_products([product], "LG", category_id) == (0, 1)

    with database.get_connection() as connection:
        rows = connection.execute(
            "SELECT price, price_value, query, category_id FROM products"
        ).fetchall()
    assert len(rows) == 1
    assert rows[0]["price"] == "900 Dhs"
    assert rows[0]["price_value"] == 900
    assert rows[0]["category_id"] == category_id

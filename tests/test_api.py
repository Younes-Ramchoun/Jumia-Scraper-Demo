from fastapi.testclient import TestClient

import app.database as database
from app.main import app
import app.main as main_module


def test_dashboard_is_available(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "Jumia Data Visualizer" in response.text


def test_stats_empty_database(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    with TestClient(app) as client:
        response = client.get("/api/stats")
        assert response.status_code == 200
        assert client.get("/api/products").json()["items"] == []
        assert response.json()["total"] == 0


def test_category_sync_persists_catalog(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    monkeypatch.setattr(
        main_module,
        "scrape_categories",
        lambda: [
            {"name": "Téléphones", "url": "https://www.jumia.ma/telephone/"},
        ],
    )
    with TestClient(app) as client:
        response = client.post("/api/categories/sync")
        categories = client.get("/api/categories").json()

    assert response.status_code == 200
    assert response.json() == {"inserted": 1, "updated": 0, "total": 1}
    assert categories["items"][0]["name"] == "Téléphones"


def test_scrape_requires_keyword_or_category(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    with TestClient(app) as client:
        response = client.post("/api/scrape", json={"pages": 1})

    assert response.status_code == 422


def test_category_only_scrape_uses_saved_category(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    captured = []

    def fake_start(query, pages, category):
        captured.append((query, pages, category))
        return True

    monkeypatch.setattr(main_module.scraper_service, "start", fake_start)
    with TestClient(app) as client:
        database.upsert_categories(
            [{"name": "Télévision", "url": "https://www.jumia.ma/electronique/"}]
        )
        category_id = database.list_categories()[0]["id"]
        response = client.post(
            "/api/scrape",
            json={"category_id": category_id, "pages": 2},
        )
        combined_response = client.post(
            "/api/scrape",
            json={"query": "tv lg", "category_id": category_id, "pages": 1},
        )

    assert response.status_code == 200
    assert response.json()["started"] is True
    assert combined_response.status_code == 200
    assert captured[0][0] is None
    assert captured[0][1] == 2
    assert captured[0][2]["id"] == category_id
    assert captured[1][0] == "tv lg"
    assert captured[1][2]["id"] == category_id


def test_delete_missing_product(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    with TestClient(app) as client:
        response = client.delete("/api/products/999")
        assert response.status_code == 200
        assert response.json()["deleted"] == 0


def test_search_and_bulk_delete_products(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    with TestClient(app) as client:
        database.upsert_products(
            [
                {
                    "name": "Xiaomi Redmi test",
                    "price": "1,200.00 Dhs",
                    "img url": "",
                    "product url": "https://example.test/redmi",
                },
                {
                    "name": "Xiaomi Poco test",
                    "price": "900.00 Dhs",
                    "img url": "",
                    "product url": "https://example.test/poco",
                },
            ],
            "test",
        )

        response = client.get("/api/products", params={"search": "redmi"})
        assert response.status_code == 200
        assert response.json()["total"] == 1
        product_id = response.json()["items"][0]["id"]

        response = client.post(
            "/api/products/delete",
            json={"ids": [product_id]},
        )
        assert response.status_code == 200
        assert response.json()["deleted"] == 1
        assert client.get("/api/products").json()["total"] == 1


def test_products_can_be_filtered_by_category(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    with TestClient(app) as client:
        database.upsert_categories(
            [{"name": "Télévision", "url": "https://www.jumia.ma/electronique/"}]
        )
        category_id = database.list_categories()[0]["id"]
        database.upsert_products(
            [{
                "name": "Smart TV",
                "price": "1,200 Dhs",
                "img url": "",
                "product url": "https://example.test/tv",
            }],
            "recherche",
            category_id,
        )
        database.upsert_products(
            [{
                "name": "Smartphone",
                "price": "900 Dhs",
                "img url": "",
                "product url": "https://example.test/phone",
            }],
            "recherche",
        )

        response = client.get(
            "/api/products",
            params={"category_id": category_id},
        )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["category"] == "Télévision"


def test_exports_are_available(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    with TestClient(app) as client:
        csv_response = client.get("/api/export", params={"format": "csv"})
        xlsx_response = client.get("/api/export", params={"format": "xlsx"})

        assert csv_response.status_code == 200
        assert "text/csv" in csv_response.headers["content-type"]
        assert "category" in csv_response.text
        assert xlsx_response.status_code == 200
        assert "spreadsheetml" in xlsx_response.headers["content-type"]

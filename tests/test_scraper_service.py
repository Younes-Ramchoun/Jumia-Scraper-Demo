import pandas as pd

import app.database as database
import app.scraper_service as scraper_service_module
from app.scraper_service import ScraperService


def test_scraper_service_saves_products_with_selected_category(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "service.db")
    database.initialize_database()
    database.upsert_categories(
        [{"name": "Télévision", "url": "https://www.jumia.ma/electronique/"}]
    )
    category = database.list_categories()[0]
    received = {}

    def fake_scrape(
        query,
        pages,
        progress_callback=None,
        stop_callback=None,
        category_url=None,
    ):
        received.update(query=query, pages=pages, category_url=category_url)
        return pd.DataFrame(
            [
                {
                    "name": "Smart TV",
                    "price": "1,200 Dhs",
                    "img url": "",
                    "product url": "https://example.test/tv",
                }
            ]
        )

    monkeypatch.setattr(scraper_service_module, "scrape", fake_scrape)
    service = ScraperService()
    assert service.start("LG", 2, category)
    assert service.thread is not None
    service.thread.join(timeout=2)

    status = service.get_status()
    with database.get_connection() as connection:
        product = connection.execute(
            "SELECT name, query, category_id FROM products"
        ).fetchone()

    assert received == {
        "query": "LG",
        "pages": 2,
        "category_url": "https://www.jumia.ma/electronique/",
    }
    assert status["running"] is False
    assert status["inserted"] == 1
    assert product["name"] == "Smart TV"
    assert product["query"] == "LG"
    assert product["category_id"] == category["id"]

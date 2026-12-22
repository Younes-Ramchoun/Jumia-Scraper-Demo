import threading
from datetime import datetime
from typing import Callable

from app.database import upsert_products
from Jumia_ETL.jumia_scraper import scrape


class ScraperService:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.status = {
            "running": False,
            "stopped": False,
            "query": "",
            "category_id": None,
            "category_name": "",
            "pages_requested": 0,
            "current_page": 0,
            "products": 0,
            "inserted": 0,
            "updated": 0,
            "message": "Pret",
            "started_at": None,
            "finished_at": None,
        }

    def start(
        self,
        query: str | None,
        pages: int,
        category: dict | None = None,
    ) -> bool:
        with self.lock:
            if self.status["running"]:
                return False
            self.stop_event.clear()
            self.status.update(
                {
                    "running": True,
                    "stopped": False,
                    "query": query or "",
                    "category_id": category["id"] if category else None,
                    "category_name": category["name"] if category else "",
                    "pages_requested": pages,
                    "current_page": 0,
                    "products": 0,
                    "inserted": 0,
                    "updated": 0,
                    "message": "Demarrage...",
                    "started_at": datetime.now().isoformat(timespec="seconds"),
                    "finished_at": None,
                }
            )
            self.thread = threading.Thread(
                target=self._run,
                args=(query, pages, category),
                daemon=True,
            )
            self.thread.start()
            return True

    def stop(self) -> None:
        self.stop_event.set()
        if self.status["running"]:
            self.status["stopped"] = True
            self.status["message"] = "Arret demande..."

    def get_status(self) -> dict:
        with self.lock:
            return dict(self.status)

    def _run(
        self,
        query: str | None,
        pages: int,
        category: dict | None,
    ) -> None:
        try:
            def on_progress(page: int, page_count: int) -> None:
                with self.lock:
                    self.status["current_page"] = page
                    self.status["message"] = (
                        f"Page {page}: {page_count} produits trouves"
                    )

            def should_stop() -> bool:
                return self.stop_event.is_set()

            dataframe = scrape(
                query,
                pages,
                progress_callback=on_progress,
                stop_callback=should_stop,
                category_url=category["url"] if category else None,
            )
            if dataframe.empty:
                inserted = updated = 0
            else:
                inserted, updated = upsert_products(
                    dataframe.to_dict(orient="records"),
                    query,
                    category["id"] if category else None,
                )

            with self.lock:
                self.status["products"] = len(dataframe)
                self.status["inserted"] = inserted
                self.status["updated"] = updated
                self.status["running"] = False
                self.status["finished_at"] = datetime.now().isoformat(
                    timespec="seconds"
                )
                if self.stop_event.is_set():
                    self.status["message"] = "Collecte arretee"
                elif len(dataframe):
                    self.status["message"] = "Collecte terminee"
                else:
                    self.status["message"] = "Aucun produit trouve"
        except Exception as error:
            with self.lock:
                self.status["running"] = False
                self.status["finished_at"] = datetime.now().isoformat(
                    timespec="seconds"
                )
                self.status["message"] = f"Erreur: {error}"


scraper_service = ScraperService()

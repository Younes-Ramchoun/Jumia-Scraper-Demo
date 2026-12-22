import io
from contextlib import asynccontextmanager
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.database import (
    get_category,
    get_connection,
    initialize_database,
    list_categories,
    upsert_categories,
)
from app.scraper_service import scraper_service
from Jumia_ETL.jumia_scraper import scrape_categories


STATIC = Path(__file__).resolve().parent / "static"

class ScrapeRequest(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    category_id: int | None = Field(default=None, ge=1)
    pages: int = Field(default=14, ge=1, le=50)


class DeleteRequest(BaseModel):
    ids: list[int]


@asynccontextmanager
async def lifespan(application: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="Jumia Data Visualizer",
    version="1.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/api/status")
def status() -> dict:
    return scraper_service.get_status()


@app.get("/api/categories")
def categories() -> dict:
    items = list_categories()
    return {"items": items, "total": len(items)}


@app.post("/api/categories/sync")
def sync_categories() -> dict:
    found = scrape_categories()
    inserted, updated = upsert_categories(found)
    return {
        "inserted": inserted,
        "updated": updated,
        "total": len(list_categories()),
    }


@app.post("/api/scrape")
def start_scrape(request: ScrapeRequest) -> dict:
    query = request.query.strip() if request.query else ""
    query = query or None
    category = (
        get_category(request.category_id)
        if request.category_id is not None
        else None
    )
    if request.category_id is not None and category is None:
        raise HTTPException(status_code=404, detail="Catégorie introuvable")
    if query is None and category is None:
        raise HTTPException(
            status_code=422,
            detail="Saisissez un mot-clé ou sélectionnez une catégorie",
        )

    started = scraper_service.start(query, request.pages, category)
    if not started:
        return {"started": False, "message": "Une collecte est deja en cours"}
    return {"started": True, "message": "Collecte demarree"}


@app.post("/api/scrape/stop")
def stop_scrape() -> dict:
    scraper_service.stop()
    return {"stopped": True}


@app.get("/api/products")
def products(
    search: str = "",
    query: str = "",
    category_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict:
    offset = (page - 1) * page_size
    filters = []
    parameters: list[object] = []
    if search:
        filters.append("(p.name LIKE ? OR p.price LIKE ?)")
        parameters.extend([f"%{search}%", f"%{search}%"])
    if query:
        filters.append("p.query = ?")
        parameters.append(query)
    if category_id is not None:
        filters.append("p.category_id = ?")
        parameters.append(category_id)

    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    with get_connection() as connection:
        count = connection.execute(
            f"SELECT COUNT(*) FROM products AS p {where}", parameters
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT p.id, p.name, p.price, p.price_value, p.image_url,
                   p.product_url, p.query, p.category_id,
                   c.name AS category, p.created_at
            FROM products AS p
            LEFT JOIN categories AS c ON c.id = p.category_id
            {where}
            ORDER BY p.created_at DESC, p.id DESC
            LIMIT ? OFFSET ?
            """,
            [*parameters, page_size, offset],
        ).fetchall()

    return {
        "items": [dict(row) for row in rows],
        "total": count,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (count + page_size - 1) // page_size),
    }


@app.get("/api/stats")
def stats() -> dict:
    with get_connection() as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]
        prices = connection.execute(
            """
            SELECT MIN(price_value), MAX(price_value), AVG(price_value),
                   COUNT(price_value)
            FROM products
            WHERE price_value IS NOT NULL
            """
        ).fetchone()
        queries = connection.execute(
            """
            SELECT COALESCE(c.name, NULLIF(p.query, ''), 'Non classé') AS name,
                   COUNT(*) AS count
            FROM products AS p
            LEFT JOIN categories AS c ON c.id = p.category_id
            GROUP BY COALESCE(c.name, NULLIF(p.query, ''), 'Non classé')
            ORDER BY count DESC
            LIMIT 10
            """
        ).fetchall()
        latest = connection.execute(
            "SELECT MAX(created_at) FROM products"
        ).fetchone()[0]

    return {
        "total": total,
        "min_price": prices[0],
        "max_price": prices[1],
        "avg_price": prices[2],
        "priced_count": prices[3],
        "latest": latest,
        "queries": [dict(row) for row in queries],
    }


@app.delete("/api/products/{product_id}")
def delete_product(product_id: int) -> dict:
    with get_connection() as connection:
        result = connection.execute(
            "DELETE FROM products WHERE id = ?", (product_id,)
        )
    return {"deleted": result.rowcount}


@app.post("/api/products/delete")
def delete_selected(request: DeleteRequest) -> dict:
    if not request.ids:
        return {"deleted": 0}
    placeholders = ",".join("?" for _ in request.ids)
    with get_connection() as connection:
        result = connection.execute(
            f"DELETE FROM products WHERE id IN ({placeholders})",
            request.ids,
        )
    return {"deleted": result.rowcount}


@app.delete("/api/products")
def delete_all() -> dict:
    with get_connection() as connection:
        result = connection.execute("DELETE FROM products")
    return {"deleted": result.rowcount}


@app.get("/api/export")
def export_data(format: str = Query(default="csv", pattern="^(csv|xlsx)$")):
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT p.name, p.price, p.image_url AS "img url",
                   p.product_url AS "product url", c.name AS category, p.query
            FROM products AS p
            LEFT JOIN categories AS c ON c.id = p.category_id
            ORDER BY p.id
            """
        ).fetchall()
    dataframe = pd.DataFrame(
        [dict(row) for row in rows],
        columns=["name", "price", "img url", "product url", "category", "query"],
    )

    if format == "xlsx":
        output = io.BytesIO()
        dataframe.to_excel(output, index=False)
        output.seek(0)
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": "attachment; filename=jumia-products.xlsx"
            },
        )

    output = io.StringIO()
    dataframe.to_csv(output, index=False)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=jumia-products.csv"},
    )

import shutil
import subprocess
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import pandas as pd
from bs4 import BeautifulSoup


SITE_URL = "https://www.jumia.ma"
ALLOWED_HOSTS = {"jumia.ma", "www.jumia.ma"}
PRODUCT_COLUMNS = ["name", "price", "img url", "product url"]
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def _site_url(href: str) -> str | None:
    absolute = urljoin(SITE_URL, href)
    parsed = urlsplit(absolute)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in ALLOWED_HOSTS:
        return None
    return urlunsplit(("https", "www.jumia.ma", parsed.path, "", ""))


def _fetch_html(
    url: str,
    stop_callback: Callable[[], bool] | None = None,
) -> str | None:
    curl = shutil.which("curl")
    if curl is None:
        raise RuntimeError("curl is required to fetch Jumia pages")

    process = subprocess.Popen(
        [
            curl,
            "--fail",
            "--silent",
            "--show-error",
            "--location",
            "--max-time",
            "30",
            "--user-agent",
            USER_AGENT,
            "--url",
            url,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    while True:
        try:
            output, error = process.communicate(timeout=0.25)
            break
        except subprocess.TimeoutExpired:
            if stop_callback is not None and stop_callback():
                process.terminate()
                process.communicate(timeout=2)
                return None

    if process.returncode != 0:
        detail = error.strip() or f"curl exited with code {process.returncode}"
        raise RuntimeError(f"Unable to fetch {url}: {detail}")
    return output


def parse_categories(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    found = []
    seen_urls = set()
    for anchor in soup.select("nav.cat-bar a[href]"):
        name = anchor.get_text(" ", strip=True)
        href = anchor.get("href", "").strip()
        url = _site_url(href) if href and href != "#" else None
        if name and url and url not in seen_urls:
            found.append({"name": name, "url": url})
            seen_urls.add(url)
    return found


def scrape_categories() -> list[dict[str, str]]:
    html = _fetch_html(SITE_URL)
    return parse_categories(html or "")


def build_listing_url(
    query: str | None,
    page: int,
    category_url: str | None = None,
) -> str:
    if page < 1:
        raise ValueError("page must be at least 1")

    listing_url = category_url or f"{SITE_URL}/catalog/"
    parsed = urlsplit(listing_url)
    if parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("category_url must point to jumia.ma")

    path = parsed.path or "/catalog/"
    if not path.endswith("/"):
        path += "/"
    parameters = dict(parse_qsl(parsed.query, keep_blank_values=True))
    parameters.pop("page", None)
    parameters.pop("q", None)
    if query and query.strip():
        parameters["q"] = query.strip()
    parameters["page"] = str(page)
    return urlunsplit(
        ("https", parsed.netloc, path, urlencode(parameters), "")
    )


def parse_products(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    products = []
    seen_urls = set()

    for card in soup.select("article.prd, div.prd"):
        link = card.select_one("a.core[href]") or card.select_one("a[href]")
        if link is None:
            continue
        link_href = link.get("href", "").strip()
        if not link_href:
            continue
        product_url = _site_url(link_href)
        if not product_url or product_url in seen_urls:
            continue

        name_element = card.select_one("h3.name, .name")
        price_element = card.select_one(".prc")
        name = (
            card.get("data-name")
            or (name_element.get_text(" ", strip=True) if name_element else "")
            or link.get("aria-label", "").strip()
        )
        price = (
            card.get("data-price")
            or (price_element.get_text(" ", strip=True) if price_element else "")
        )
        if not name or not price:
            continue

        image = card.select_one("img")
        image_href = ""
        if image is not None:
            image_href = (
                image.get("data-src")
                or image.get("data-lazy-src")
                or image.get("src")
                or ""
            ).strip()

        products.append(
            {
                "name": name.strip(),
                "price": price.strip(),
                "img url": urljoin(SITE_URL, image_href) if image_href else "",
                "product url": product_url,
            }
        )
        seen_urls.add(product_url)

    return products


def scrape(
    query: str | None,
    pages: int,
    progress_callback: Callable[[int, int], None] | None = None,
    stop_callback: Callable[[], bool] | None = None,
    category_url: str | None = None,
) -> pd.DataFrame:
    if pages < 1:
        raise ValueError("pages must be at least 1")

    collected = []
    known_urls = set()
    for page in range(1, pages + 1):
        if stop_callback is not None and stop_callback():
            break

        page_url = build_listing_url(query, page, category_url)
        html = _fetch_html(page_url, stop_callback)
        if html is None:
            break

        page_products = parse_products(html)
        for product in page_products:
            if product["product url"] not in known_urls:
                collected.append(product)
                known_urls.add(product["product url"])
        if progress_callback is not None:
            progress_callback(page, len(page_products))

    return pd.DataFrame(collected, columns=PRODUCT_COLUMNS)

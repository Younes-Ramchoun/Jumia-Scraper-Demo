import subprocess
from urllib.parse import parse_qs, urlparse

import Jumia_ETL.jumia_scraper as scraper


def test_stop_terminates_running_curl(monkeypatch) -> None:
    class SlowCurl:
        returncode = None
        terminated = False

        def communicate(self, timeout=None):
            if self.terminated:
                self.returncode = -15
                return "", ""
            raise subprocess.TimeoutExpired("curl", timeout)

        def terminate(self) -> None:
            self.terminated = True

    process = SlowCurl()
    stop_checks = 0

    def should_stop() -> bool:
        nonlocal stop_checks
        stop_checks += 1
        return stop_checks >= 2

    monkeypatch.setattr(scraper.shutil, "which", lambda _: "curl")
    monkeypatch.setattr(
        scraper.subprocess,
        "Popen",
        lambda *args, **kwargs: process,
    )

    result = scraper.scrape("redmi", 1, stop_callback=should_stop)

    assert process.terminated
    assert result.empty


def test_parse_categories_from_jumia_navigation() -> None:
    html = """
    <nav class="cat-bar">
      <a href="/telephone-tablette/">Téléphone &amp; Tablette</a>
      <a href="https://www.jumia.ma/mlp-electromenager/">Électroménager</a>
      <a href="https://example.com/ignore/">External</a>
      <a href="#">Other</a>
    </nav>
    """

    categories = scraper.parse_categories(html)

    assert categories == [
        {
            "name": "Téléphone & Tablette",
            "url": "https://www.jumia.ma/telephone-tablette/",
        },
        {
            "name": "Électroménager",
            "url": "https://www.jumia.ma/mlp-electromenager/",
        },
    ]


def test_category_listing_url_supports_keyword_and_page() -> None:
    url = scraper.build_listing_url(
        "tv lg",
        2,
        "https://www.jumia.ma/electronique/",
    )
    parsed = urlparse(url)

    assert parsed.path == "/electronique/"
    assert parse_qs(parsed.query) == {"q": ["tv lg"], "page": ["2"]}


def test_keyword_listing_url_uses_search_endpoint() -> None:
    url = scraper.build_listing_url("iphone", 1)
    parsed = urlparse(url)

    assert parsed.path == "/catalog/"
    assert parse_qs(parsed.query) == {"q": ["iphone"], "page": ["1"]}


def test_parse_products_extracts_fields_and_skips_incomplete_cards() -> None:
    html = """
    <article class="prd">
      <a class="core" href="/smartphone-1.html">
        <h3 class="name"> Smartphone test </h3>
        <img data-src="/images/phone.jpg" src="placeholder.gif">
      </a>
      <div class="prc">1,299 Dhs</div>
    </article>
    <article class="prd">
      <a class="core" href="/incomplete.html"><h3 class="name">Incomplete</h3></a>
    </article>
    """

    assert scraper.parse_products(html) == [
        {
            "name": "Smartphone test",
            "price": "1,299 Dhs",
            "img url": "https://www.jumia.ma/images/phone.jpg",
            "product url": "https://www.jumia.ma/smartphone-1.html",
        }
    ]

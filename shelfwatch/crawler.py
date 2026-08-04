from dataclasses import dataclass
from decimal import Decimal
import re
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import requests

ROOT = "https://books.toscrape.com/"
START = ROOT + "catalogue/page-1.html"
AGENT = "ShelfWatch"
STARS = "Zero One Two Three Four Five".split()


@dataclass(frozen=True)
class Book:
    url: str
    title: str
    price_pence: int
    stars: int
    availability: str


def catalog_url(page, href):
    url = urljoin(page, href)
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "books.toscrape.com":
        raise ValueError(f"Unexpected catalog link: {url}")
    return url


def parse_page(html, page):
    soup = BeautifulSoup(html, "html.parser")
    books = []
    for card in soup.select("article.product_pod"):
        link = card.select_one("h3 a[title][href]")
        price = card.select_one(".price_color")
        rating = card.select_one(".star-rating")
        stock = card.select_one(".availability")
        if not all((link, price, rating, stock)):
            raise ValueError(f"Incomplete listing on {page}")
        amount = re.fullmatch(r"£(\d+\.\d{2})", price.get_text(strip=True))
        stars = next((i for i in range(1, 6) if STARS[i] in rating["class"]), None)
        title = link["title"].strip()
        availability = " ".join(stock.stripped_strings)
        if not (amount and stars and title and availability and link["href"]):
            raise ValueError(f"Invalid listing on {page}")
        books.append(Book(catalog_url(page, link["href"]), title,
                          int(Decimal(amount[1]) * 100), stars, availability))
    if not books:
        raise ValueError(f"No listings found on {page}. Check the site's markup.")
    next_item = soup.select_one("li.next")
    if next_item and not next_item.select_one("a[href]"):
        raise ValueError("Invalid pagination link")
    return books, catalog_url(page, next_item.a["href"]) if next_item else None


def fetch(session, url):
    for attempt in range(3):
        try:
            response = session.get(url, timeout=(5, 20), allow_redirects=False)
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
            continue
        if response.status_code in (502, 503, 504) and attempt < 2 and "Retry-After" not in response.headers:
            time.sleep(2 ** attempt)
            continue
        return response


def parse_details(html, url):
    soup = BeautifulSoup(html, "html.parser")
    fields = {row.th.get_text(strip=True): row.td.get_text(strip=True)
              for row in soup.select("table.table-striped tr") if row.th and row.td}
    path = soup.select(".breadcrumb li a")
    stock = re.fullmatch(r"In stock \((\d+) available\)", fields.get("Availability", ""))
    if stock:
        quantity = int(stock[1])
    elif fields.get("Availability", "").lower() == "out of stock":
        quantity = 0
    else:
        raise ValueError(f"Unrecognized stock quantity on {url}")
    if not fields.get("UPC") or len(path) < 3:
        raise ValueError(f"Missing product metadata on {url}")
    return fields["UPC"], path[-1].get_text(strip=True), quantity


def crawl(limit, delay, progress, details=None):
    with requests.Session() as session:
        session.headers["User-Agent"] = AGENT + "/1.0"
        robots = fetch(session, ROOT + "robots.txt")
        rules = RobotFileParser()
        if robots.status_code == 200:
            rules.parse(robots.text.splitlines())
        elif robots.status_code in (404, 410):
            rules.parse([])
        else:
            raise ValueError(f"Cannot verify robots.txt (HTTP {robots.status_code})")
        interval = max(delay, rules.crawl_delay(AGENT) or 0)
        page, pages, books = START, set(), {}
        def read(url):
            if not rules.can_fetch(AGENT, url):
                raise ValueError(f"Disallowed URL: {url}")
            time.sleep(interval)
            response = fetch(session, url)
            if response.status_code != 200:
                raise ValueError(f"HTTP {response.status_code} on {url}")
            return response.content

        while page and len(pages) < limit:
            if page in pages:
                raise ValueError(f"Repeated page: {page}")
            listed, following = parse_page(read(page), page)
            pages.add(page)
            books.update((book.url, book) for book in listed)
            progress(f"Page {len(pages)} · {len(books)} unique books")
            page = following
        if details is not None:
            for index, url in enumerate(books, 1):
                details[url] = parse_details(read(url), url)
                progress(f"Product details {index}/{len(books)}")
        return list(books.values()), len(pages), page is None

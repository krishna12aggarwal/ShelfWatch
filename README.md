# ShelfWatch

ShelfWatch scrapes [Books to Scrape](https://books.toscrape.com/), a practice bookstore, and saves dated observations in SQLite. Compare two crawls to find price or stock changes, export the listings, or open the [interactive example report](catalog.html) to explore a saved snapshot.

## How to run it

Use Python 3.10 or newer. From the project directory, create and activate a virtual environment.

**macOS or Linux**

```sh
python3 -m venv .venv
source .venv/bin/activate
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the project, scrape two listing pages, and export the latest snapshot.

```sh
python -m pip install -e .
shelfwatch crawl --pages 2
shelfwatch history
shelfwatch export books.csv
```

Use `shelfwatch export books.json` for JSON. Exports require a new filename. The default database is `shelfwatch.sqlite3` in the current directory. Put `--db PATH` before the command to work with a separate database. You can use `python -m shelfwatch` wherever these examples use `shelfwatch`.

## Tools used

| Tool                      | Role                                                                                                       |
| ------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Python and argparse       | Run the command-line interface and coordinate collection, comparison, and export.                          |
| Requests                  | Fetch listing and product pages using a shared HTTP session, timeouts, and retries for temporary failures. |
| Beautiful Soup 4          | Parse listing cards, pagination links, breadcrumbs, and product tables from HTML.                          |
| urllib                    | Resolve relative links and interpret the site's robots.txt rules.                                          |
| SQLite via sqlite3        | Commit a crawl as one transaction and retain earlier observations for comparison.                          |
| csv and json              | Write UTF-8 data files with decimal GBP prices.                                                            |
| HTML, CSS, and JavaScript | Display a standalone report with title search, category filtering, price sorting, and expandable history.  |
| unittest                  | Run the offline parser, storage, export, and reporting checks.                                             |

## How pagination is handled

1. The crawler starts at `/catalogue/page-1.html`. It reads the book cards and looks for the next-page anchor inside `li.next`.
2. It resolves the anchor's relative URL against the current page and follows it. It keeps a set of visited pages to detect loops and deduplicates books by absolute product URL.
3. A missing next-page control marks the end of the catalog. Reaching `--pages` earlier stops collection at that limit. The default is three pages. Run `shelfwatch history` to see whether a snapshot reached the last page.
4. The crawler checks robots.txt and waits at least one second between pages. Use `--delay 3` for a longer interval. If a request or parser fails, the pending snapshot is discarded.

## Sample output and full data dump

| File                                        | Contents                                                                                                    |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| [Sample CSV](data/sample.json)              | 20 book listings from a one-page crawl, plus a header.                                                      |
| [Full catalog JSON](data/full_catalog.json) | 1,000 unique book listings collected across all 50 pages.                                                   |
| [SQLite data dump](data/shelfwatch.sql)     | Restorable database schema and all saved snapshots, including product details from the two detailed crawls. |

The CSV and JSON files contain `title`, `url`, `price_gbp`, `stars`, and `availability`. Prices are decimal strings in GBP and ratings are integers from 1 to 5 in JSON. The bookstore supplies sample prices and stock labels.

To reproduce the full export, give the crawl a page limit above the catalog size and confirm that history reports `full catalog`.

```sh
shelfwatch --db full.sqlite3 crawl --pages 10000
shelfwatch --db full.sqlite3 history
shelfwatch --db full.sqlite3 export full_catalog.json
```

If you have the SQLite command-line tool, restore the SQL dump into a new database with the commands below.

```sh
sqlite3 restored.sqlite3 ".read data/shelfwatch.sql"
shelfwatch --db restored.sqlite3 history
```

## Product details and comparisons

```sh
shelfwatch crawl --pages 1 --details
shelfwatch report latest.html
```

Detail mode visits each unique product page to collect its category, UPC, and available unit count. One typical listing page adds 20 product requests. Open the HTML file locally and expand a title to see its dated observations. A dash in the units column indicates that the crawl collected listing data only. To inspect a past snapshot, run `shelfwatch report earlier.html --run 1`.

Repeat the crawl and run `shelfwatch diff` to compare the two latest snapshots. The comparison matches books by URL and checks price, availability, stars, and title. When both observations contain product details, it also compares quantity, category, and UPC. Use the same page limit for comparable coverage. Successive crawls of the practice store can return identical data.

## Run the offline tests

```sh
python -m unittest discover -s tests -v
```

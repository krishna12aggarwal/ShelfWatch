from collections import defaultdict
from html import escape
from importlib.resources import files
from statistics import median
from string import Template


def gbp(pence):
    return f"£{pence / 100:,.2f}"


def history_table(records):
    lines = []
    for item in records:
        lines.append(f"<tr><td>#{item['run_id']} · {escape(item['collected'])}</td>"
                     f"<td>{gbp(item['price_pence'])}</td><td>{escape(item['availability'])}</td>"
                     f"<td>{item['quantity'] if item['quantity'] is not None else '—'}</td></tr>")
    return ('<table><caption>Observation history</caption><thead><tr><th>Snapshot · UTC</th>'
            '<th>Price</th><th>Availability</th><th>Units</th></tr></thead><tbody>'
            + "".join(lines) + "</tbody></table>")


def write_report(db, run, output):
    snapshot = db.execute("SELECT * FROM runs WHERE id=?", (run,)).fetchone()
    if snapshot is None:
        raise ValueError(f"No snapshot with ID {run}")
    observations = defaultdict(list)
    for row in db.execute("""
        SELECT b.*, r.collected, d.upc, d.category, d.quantity FROM books current
        JOIN books b ON b.url=current.url AND b.run_id<=current.run_id
        JOIN runs r ON r.id=b.run_id
        LEFT JOIN product_details d ON d.url=b.url AND d.run_id=b.run_id
        WHERE current.run_id=? ORDER BY current.title COLLATE NOCASE,current.url,b.run_id DESC
    """, (run,)):
        observations[row["url"]].append(row)
    if not observations:
        raise ValueError("Snapshot contains no books")
    cards, prices, categories = [], [], set()
    for records in observations.values():
        book = records[0]
        price = book["price_pence"]
        prices.append(price)
        category = book["category"] or ""
        if category:
            categories.add(category)
        meta = [category, book["availability"]]
        if book["upc"]:
            meta.append("UPC " + book["upc"])
        cards.append(f'<details data-price="{price}" data-category="{escape(category)}">'
                     f'<summary><span><strong>{escape(book["title"])}</strong>'
                     f'<small>{escape(" · ".join(filter(None, meta)))}</small></span>'
                     f'<span class="rating">{book["stars"]} ★</span><b>{gbp(price)}</b></summary>'
                     + history_table(records) + "</details>")
    template = files("shelfwatch").joinpath("report.html").read_text(encoding="utf-8")
    body = Template(template).substitute(
        run=run, date=escape(snapshot["collected"]), pages=snapshot["pages"],
        scope="Full catalog" if snapshot["complete"] else "Page limit reached",
        total=len(prices), median=gbp(median(prices)), cheapest=gbp(min(prices)),
        options="".join(f"<option>{escape(c)}</option>" for c in sorted(categories)),
        cards="\n".join(cards))
    with output.open("x", encoding="utf-8") as stream:
        stream.write(body)

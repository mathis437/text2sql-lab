"""The benchmark: ~100 business questions on the Chinook music-store database.

Questions come from templates with several phrasings and parameters, so the set is
reproducible and every item has a gold query executed on the real database.  Families
are tagged easy / medium / hard.  Gold queries avoid ties at top-k cutoffs (checked)."""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from . import sqlexec

BENCH = Path("data/benchmark.jsonl")
SEED = 42

FULL = "e.FirstName || ' ' || e.LastName"
CFULL = "c.FirstName || ' ' || c.LastName"
REV = "SUM(il.UnitPrice * il.Quantity)"

# (family, difficulty, ordered, phrasings, params, gold template, optional top-k check)
# `{x}` placeholders are filled from each params dict.
FAMILIES = [
    ("customers_in_country", "easy", False,
     ["How many customers are from {country}?", "What is the number of customers located in {country}?"],
     [{"country": c} for c in ["USA", "Canada", "France", "Brazil", "Germany", "United Kingdom"]],
     "SELECT COUNT(*) FROM Customer WHERE Country = '{country}'", None),
    ("tracks_longer_than", "easy", False,
     ["How many tracks are longer than {m} minutes?", "Count the tracks that last more than {m} minutes."],
     [{"m": m} for m in [3, 4, 5, 6, 8, 10]],
     "SELECT COUNT(*) FROM Track WHERE Milliseconds > {m} * 60000", None),
    ("invoices_in_year", "easy", False,
     ["How many invoices were issued in {y}?", "What is the number of invoices dated in {y}?"],
     [{"y": y} for y in [2020, 2021, 2022, 2023, 2024, 2025]],
     "SELECT COUNT(*) FROM Invoice WHERE strftime('%Y', InvoiceDate) = '{y}'", None),
    ("employees_by_title", "easy", False,
     ["List the full names of all employees whose title is '{title}'.", "Who are the employees titled '{title}'? Give their full names."],
     [{"title": t} for t in ["Sales Support Agent", "IT Staff", "General Manager", "IT Manager", "Sales Manager"]],
     "SELECT e.FirstName || ' ' || e.LastName FROM Employee e WHERE e.Title = '{title}'", None),
    ("top_artists_by_albums", "medium", False,
     ["Which {k} artists have the most albums? Return the artist name and the number of albums.",
      "Name the top {k} artists by album count, with their album counts."],
     [{"k": k} for k in [3, 4, 5, 6, 7, 8]],
     "SELECT ar.Name, COUNT(*) AS n FROM Artist ar JOIN Album al ON al.ArtistId = ar.ArtistId GROUP BY ar.ArtistId ORDER BY n DESC, ar.Name LIMIT {k}",
     ("SELECT COUNT(*) AS n FROM Artist ar JOIN Album al ON al.ArtistId = ar.ArtistId GROUP BY ar.ArtistId ORDER BY n DESC", "k")),
    ("revenue_by_genre", "medium", False,
     ["What is the total revenue from {genre} tracks?", "How much revenue did the {genre} genre generate?"],
     [{"genre": g} for g in ["Rock", "Latin", "Metal", "Jazz", "Pop", "Blues"]],
     "SELECT ROUND(SUM(il.UnitPrice * il.Quantity), 2) FROM InvoiceLine il JOIN Track t ON t.TrackId = il.TrackId JOIN Genre g ON g.GenreId = t.GenreId WHERE g.Name = '{genre}'", None),
    ("tracks_on_album", "medium", False,
     ["How many tracks are on the album '{album}'?", "Count the tracks of the album titled '{album}'."],
     [{"album": a} for a in ["Let There Be Rock", "Big Ones", "Jagged Little Pill", "Greatest Hits", "Chronicle, Vol. 1", "Minha Historia"]],
     "SELECT COUNT(*) FROM Track t JOIN Album a ON a.AlbumId = t.AlbumId WHERE a.Title = '{album}'", None),
    ("top_customer_in_year", "medium", False,
     ["Which customer spent the most in {y}? Return the customer's full name and the total spent.",
      "Who was the biggest-spending customer in {y}, and how much did they spend? Give the full name."],
     [{"y": y} for y in [2021, 2022, 2023, 2024, 2025]],
     "SELECT c.FirstName || ' ' || c.LastName, ROUND(SUM(i.Total), 2) AS s FROM Invoice i JOIN Customer c ON c.CustomerId = i.CustomerId WHERE strftime('%Y', i.InvoiceDate) = '{y}' GROUP BY c.CustomerId ORDER BY s DESC LIMIT 1",
     ("SELECT ROUND(SUM(i.Total), 2) AS s FROM Invoice i WHERE strftime('%Y', i.InvoiceDate) = '{y}' GROUP BY i.CustomerId ORDER BY s DESC", 1)),
    ("top_countries_by_revenue", "medium", False,
     ["What were the {k} highest-grossing billing countries in {y}? Return each country and its revenue.",
      "List the top {k} billing countries by revenue in {y}, with revenue."],
     [{"k": 3, "y": 2021}, {"k": 3, "y": 2022}, {"k": 4, "y": 2023}, {"k": 2, "y": 2024}, {"k": 3, "y": 2025}, {"k": 5, "y": 2023}],
     "SELECT BillingCountry, ROUND(SUM(Total), 2) AS s FROM Invoice WHERE strftime('%Y', InvoiceDate) = '{y}' GROUP BY BillingCountry ORDER BY s DESC, BillingCountry LIMIT {k}",
     ("SELECT ROUND(SUM(Total), 2) AS s FROM Invoice WHERE strftime('%Y', InvoiceDate) = '{y}' GROUP BY BillingCountry ORDER BY s DESC", "k")),
    ("avg_invoice_by_country", "medium", False,
     ["What is the average invoice total for invoices billed to {country}?", "Average value of an invoice billed in {country}?"],
     [{"country": c} for c in ["USA", "Canada", "France", "Brazil", "Germany", "Ireland"]],
     "SELECT ROUND(AVG(Total), 2) FROM Invoice WHERE BillingCountry = '{country}'", None),
    ("customers_never_bought_genre", "hard", False,
     ["How many customers have never purchased a {genre} track?", "Count the customers who have not bought any {genre} track."],
     [{"genre": g} for g in ["Metal", "Latin", "Jazz", "Blues", "Reggae", "Pop"]],
     "SELECT COUNT(*) FROM Customer c WHERE NOT EXISTS (SELECT 1 FROM Invoice i JOIN InvoiceLine il ON il.InvoiceId = i.InvoiceId JOIN Track t ON t.TrackId = il.TrackId JOIN Genre g ON g.GenreId = t.GenreId WHERE i.CustomerId = c.CustomerId AND g.Name = '{genre}')", None),
    ("top_genre_each_year", "hard", False,
     ["For each year, which genre sold the most tracks? Return the year, the genre name and the number of tracks sold.",
      "For every year in the data, give the best-selling genre by tracks sold, with the year and the count."],
     [{}],
     "WITH g AS (SELECT strftime('%Y', i.InvoiceDate) AS y, ge.Name AS gn, SUM(il.Quantity) AS q FROM Invoice i JOIN InvoiceLine il ON il.InvoiceId = i.InvoiceId JOIN Track t ON t.TrackId = il.TrackId JOIN Genre ge ON ge.GenreId = t.GenreId GROUP BY y, ge.GenreId), r AS (SELECT y, gn, q, RANK() OVER (PARTITION BY y ORDER BY q DESC) AS rk FROM g) SELECT y, gn, q FROM r WHERE rk = 1",
     ("SELECT 1", None)),
    ("agent_revenue_ranking", "hard", True,
     ["Rank the sales support agents by the revenue from the customers they support{scope}. Return the agent's full name and the revenue, highest first.",
      "Which support agents bring in the most revenue through their customers{scope}? List full name and revenue in descending order."],
     [{"scope": "", "sf": ""}] + [{"scope": f" in {y}", "sf": f"AND strftime('%Y', i.InvoiceDate) = '{y}'"} for y in [2021, 2022, 2023, 2024, 2025]],
     "SELECT e.FirstName || ' ' || e.LastName, ROUND(SUM(i.Total), 2) AS s FROM Employee e JOIN Customer c ON c.SupportRepId = e.EmployeeId JOIN Invoice i ON i.CustomerId = c.CustomerId WHERE 1=1 {sf} GROUP BY e.EmployeeId ORDER BY s DESC",
     ("SELECT ROUND(SUM(i.Total), 2) AS s FROM Employee e JOIN Customer c ON c.SupportRepId = e.EmployeeId JOIN Invoice i ON i.CustomerId = c.CustomerId WHERE 1=1 {sf} GROUP BY e.EmployeeId ORDER BY s DESC", "all")),
    ("top_customers_revenue_share", "hard", False,
     ["What percentage of total revenue comes from the top {k} customers by spend? Round to 2 decimals.",
      "The {k} biggest customers account for what share of total revenue, as a percentage with 2 decimals?"],
     [{"k": k} for k in [3, 5, 10, 15, 20]],
     "WITH s AS (SELECT CustomerId, SUM(Total) AS t FROM Invoice GROUP BY CustomerId), top AS (SELECT t FROM s ORDER BY t DESC LIMIT {k}) SELECT ROUND(100.0 * (SELECT SUM(t) FROM top) / (SELECT SUM(t) FROM s), 2)",
     None),
    ("monthly_revenue_change", "hard", True,
     ["For {y}, list each month with its revenue and the change versus the previous month. The first month has no change.",
      "Give the month-by-month revenue for {y} (month number, revenue) and the difference from the month before; leave the first month's difference empty."],
     [{"y": y} for y in [2021, 2022, 2023, 2024, 2025]],
     "WITH m AS (SELECT CAST(strftime('%m', InvoiceDate) AS INTEGER) AS mo, ROUND(SUM(Total), 2) AS rev FROM Invoice WHERE strftime('%Y', InvoiceDate) = '{y}' GROUP BY mo) SELECT mo, rev, ROUND(rev - LAG(rev) OVER (ORDER BY mo), 2) FROM m ORDER BY mo",
     None),
    ("artists_in_many_playlists", "hard", False,
     ["Which artists have tracks in more than {n} different playlists? Return the artist name and the number of distinct playlists.",
      "List artists whose tracks appear in over {n} distinct playlists, with that number."],
     [{"n": n} for n in [2, 3, 4, 5, 6, 7]],
     "SELECT ar.Name, COUNT(DISTINCT pt.PlaylistId) AS n FROM Artist ar JOIN Album al ON al.ArtistId = ar.ArtistId JOIN Track t ON t.AlbumId = al.AlbumId JOIN PlaylistTrack pt ON pt.TrackId = t.TrackId GROUP BY ar.ArtistId HAVING n > {n}",
     None),
    ("above_average_customers", "hard", False,
     ["How many customers spent more than the average customer{scope}?", "Count the customers whose total spend{scope} is above the average customer's spend."],
     [{"scope": "", "sf": ""}] + [{"scope": f" in {y}", "sf": f"WHERE strftime('%Y', InvoiceDate) = '{y}'"} for y in [2021, 2022, 2023, 2024, 2025]],
     "WITH s AS (SELECT CustomerId, SUM(Total) AS t FROM Invoice {sf} GROUP BY CustomerId) SELECT COUNT(*) FROM s WHERE t > (SELECT AVG(t) FROM s)",
     None),
    ("longest_track_in_genre", "hard", False,
     ["What is the longest {genre} track? Return its name and its length in minutes, rounded to 2 decimals.",
      "Find the {genre} track with the greatest duration; give the name and the duration in minutes (2 decimals)."],
     [{"genre": g} for g in ["Rock", "Jazz", "Metal", "Latin", "Pop", "Blues"]],
     "SELECT t.Name, ROUND(t.Milliseconds / 60000.0, 2) FROM Track t JOIN Genre g ON g.GenreId = t.GenreId WHERE g.Name = '{genre}' ORDER BY t.Milliseconds DESC LIMIT 1",
     ("SELECT t.Milliseconds AS m FROM Track t JOIN Genre g ON g.GenreId = t.GenreId WHERE g.Name = '{genre}' ORDER BY m DESC", 1)),
]


def _tie_free(conn, check, params) -> bool:
    """True when the ranking has no tie at the cutoff, so the gold answer is unambiguous."""
    sql, k = check
    if sql == "SELECT 1":
        return True
    _, rows = sqlexec.run(sql.format(**params), conn)
    vals = [r[-1] if len(r) else r[0] for r in rows]
    if k == "all":  # full ordering must be strict
        return len(set(vals)) == len(vals)
    k = params[k] if isinstance(k, str) else k
    return len(vals) <= k or vals[k - 1] != vals[k]


def build(db_path=sqlexec.DB_PATH, seed: int = SEED):
    rng = random.Random(seed)
    conn = sqlexec.connect(db_path)
    items = []
    for fam, diff, ordered, phrasings, params_list, gold, check in FAMILIES:
        pool = []
        for params in params_list:
            sql = gold.format(**params)
            _, rows = sqlexec.run(sql, conn)
            if not rows:
                continue
            if check and not _tie_free(conn, check, params):
                continue
            pool.append((params, sql, rows))
        for params, sql, rows in pool:
            q = rng.choice(phrasings).format(**params)
            items.append({"family": fam, "difficulty": diff, "ordered": ordered, "question": q, "gold_sql": sql, "gold_rows": len(rows)})
    # stable ids, then a stratified split: within each family, alternate after a seeded shuffle
    for n, it in enumerate(items, 1):
        it["id"] = f"Q{n:03d}"
    by_fam = {}
    for it in items:
        by_fam.setdefault(it["family"], []).append(it)
    for fam, lst in by_fam.items():
        order = lst[:]
        rng.shuffle(order)
        for i, it in enumerate(order):
            it["split"] = "tuning" if i % 2 == 0 else "frozen"
    conn.close()
    return items


def write(items, path=BENCH):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("".join(json.dumps(i, sort_keys=True) + "\n" for i in items))


def load(path=BENCH):
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def fingerprint(items) -> str:
    h = hashlib.sha256()
    for it in sorted(items, key=lambda x: x["id"]):
        h.update(f"{it['id']}|{it['question']}|{it['gold_sql']}".encode())
    return h.hexdigest()[:16]


def ids_fingerprint(items) -> str:
    return hashlib.sha256("\n".join(sorted(i["id"] for i in items)).encode()).hexdigest()[:16]

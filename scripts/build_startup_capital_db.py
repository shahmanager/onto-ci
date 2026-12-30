"""Build the normalized SQLite database for the Indian startup funding sample.

Source: Fliar Research, Indian Startup Funding Rounds 2015 to 2026 (sample release).
License: CC BY-NC 4.0. See examples/startup_capital/ATTRIBUTION.md.
"""

from __future__ import annotations

import csv
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "examples" / "startup_capital"
CSV_PATH = BASE / "india_startup_funding_sample.csv"
DB_PATH = BASE / "startup_capital.sqlite"

SCHEMA = """
CREATE TABLE cities (
    city_id INTEGER PRIMARY KEY,
    city_name TEXT NOT NULL UNIQUE
);

CREATE TABLE sectors (
    sector_id INTEGER PRIMARY KEY,
    sector_name TEXT NOT NULL UNIQUE
);

CREATE TABLE companies (
    company_id INTEGER PRIMARY KEY,
    company_domain TEXT NOT NULL UNIQUE,
    company_name TEXT NOT NULL,
    city_id INTEGER NOT NULL,
    sector_id INTEGER NOT NULL,
    founded_year INTEGER NOT NULL,
    FOREIGN KEY (city_id) REFERENCES cities (city_id),
    FOREIGN KEY (sector_id) REFERENCES sectors (sector_id)
);

CREATE TABLE investors (
    investor_id INTEGER PRIMARY KEY,
    investor_name TEXT NOT NULL UNIQUE
);

CREATE TABLE funding_rounds (
    round_id TEXT PRIMARY KEY,
    company_id INTEGER NOT NULL,
    lead_investor_id INTEGER,
    announced_date TEXT NOT NULL,
    year INTEGER NOT NULL,
    stage TEXT NOT NULL,
    amount_usd REAL,
    amount_status TEXT NOT NULL,
    investor_count INTEGER NOT NULL,
    news_mentions INTEGER NOT NULL,
    news_source TEXT,
    news_url TEXT,
    fliar_profile_url TEXT,
    FOREIGN KEY (company_id) REFERENCES companies (company_id),
    FOREIGN KEY (lead_investor_id) REFERENCES investors (investor_id)
);

CREATE INDEX idx_rounds_year ON funding_rounds (year);
CREATE INDEX idx_rounds_company ON funding_rounds (company_id);
CREATE INDEX idx_rounds_investor ON funding_rounds (lead_investor_id);
CREATE INDEX idx_companies_city ON companies (city_id);
CREATE INDEX idx_companies_sector ON companies (sector_id);
"""


def _clean(value: str) -> str:
    return (value or "").strip()


def _int(value: str, field: str, line: int) -> int:
    text = _clean(value)
    if not text:
        raise ValueError(f"Missing integer {field} on line {line}")
    return int(float(text))


def _optional_int(value: str):
    text = _clean(value)
    return int(float(text)) if text else None


def _optional_float(value: str):
    text = _clean(value)
    return float(text) if text else None


def build(csv_path: Path = CSV_PATH, db_path: Path = DB_PATH) -> dict:
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("Source CSV is empty")

    city_names = sorted({(_clean(r["city"]) or "Unknown") for r in rows})
    sector_names = sorted({(_clean(r["sector"]) or "Unknown") for r in rows})
    investor_names = sorted({_clean(r["lead_investor"]) for r in rows if _clean(r["lead_investor"])})

    city_ids = {name: i + 1 for i, name in enumerate(city_names)}
    sector_ids = {name: i + 1 for i, name in enumerate(sector_names)}
    investor_ids = {name: i + 1 for i, name in enumerate(investor_names)}

    companies_by_domain = {}
    for row in rows:
        domain = _clean(row["company_domain"]).lower()
        if not domain:
            raise ValueError(f"Blank company_domain for round {row['round_id']}")
        name = _clean(row["company_name"])
        city = _clean(row["city"]) or "Unknown"
        sector = _clean(row["sector"]) or "Unknown"
        founded = _int(row["founded_year"], "founded_year", 0)
        previous = companies_by_domain.get(domain)
        if previous is None:
            companies_by_domain[domain] = {
                "company_domain": domain,
                "company_name": name,
                "city_id": city_ids[city],
                "sector_id": sector_ids[sector],
                "founded_year": founded,
            }
        elif previous["company_name"] != name:
            raise ValueError(f"Company domain {domain} maps to multiple names")

    company_rows = sorted(companies_by_domain.values(), key=lambda x: x["company_domain"])
    company_ids = {row["company_domain"]: i + 1 for i, row in enumerate(company_rows)}

    rounds = []
    for line, row in enumerate(rows, start=2):
        domain = _clean(row["company_domain"]).lower()
        lead = _clean(row["lead_investor"])
        rounds.append({
            "round_id": _clean(row["round_id"]),
            "company_id": company_ids[domain],
            "lead_investor_id": investor_ids.get(lead) if lead else None,
            "announced_date": _clean(row["announced_date"]),
            "year": _int(row["year"], "year", line),
            "stage": _clean(row["stage"]) or "Unknown",
            "amount_usd": _optional_float(row["amount_usd"]),
            "amount_status": _clean(row["amount_status"]),
            "investor_count": _int(row["investor_count"], "investor_count", line),
            "news_mentions": _int(row["news_mentions"], "news_mentions", line),
            "news_source": _clean(row["news_source"]) or None,
            "news_url": _clean(row["news_url"]) or None,
            "fliar_profile_url": _clean(row["fliar_profile_url"]) or None,
        })
    rounds.sort(key=lambda x: x["round_id"])
    if len({r["round_id"] for r in rounds}) != len(rounds):
        raise ValueError("Duplicate round_id in source CSV")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(db_path.suffix + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO cities (city_id, city_name) VALUES (?, ?)",
            [(city_ids[name], name) for name in city_names],
        )
        conn.executemany(
            "INSERT INTO sectors (sector_id, sector_name) VALUES (?, ?)",
            [(sector_ids[name], name) for name in sector_names],
        )
        conn.executemany(
            """INSERT INTO companies
               (company_id, company_domain, company_name, city_id, sector_id, founded_year)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (
                    company_ids[row["company_domain"]],
                    row["company_domain"],
                    row["company_name"],
                    row["city_id"],
                    row["sector_id"],
                    row["founded_year"],
                )
                for row in company_rows
            ],
        )
        conn.executemany(
            "INSERT INTO investors (investor_id, investor_name) VALUES (?, ?)",
            [(investor_ids[name], name) for name in investor_names],
        )
        conn.executemany(
            """INSERT INTO funding_rounds
               (round_id, company_id, lead_investor_id, announced_date, year, stage,
                amount_usd, amount_status, investor_count, news_mentions, news_source,
                news_url, fliar_profile_url)
               VALUES (:round_id, :company_id, :lead_investor_id, :announced_date, :year, :stage,
                       :amount_usd, :amount_status, :investor_count, :news_mentions, :news_source,
                       :news_url, :fliar_profile_url)""",
            rounds,
        )
        conn.commit()
    finally:
        conn.close()

    if db_path.exists():
        db_path.unlink()
    os.replace(tmp_path, db_path)
    return {
        "rounds": len(rounds),
        "companies": len(company_rows),
        "investors": len(investor_names),
        "cities": len(city_names),
        "sectors": len(sector_names),
    }


def main():
    counts = build()
    print(
        "Built {db}: rounds={rounds} companies={companies} investors={investors} cities={cities} sectors={sectors}".format(
            db=DB_PATH, **counts
        )
    )


if __name__ == "__main__":
    main()

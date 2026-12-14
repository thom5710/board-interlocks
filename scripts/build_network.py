"""Load the filtered filings into DuckDB and build the networks with SQL.

Why DuckDB and plain SQL (no dbt here): the whole transform is three short SQL
files. DuckDB runs them from a single local file with no server, and anyone who
clones the repo can rerun it. dbt would add setup without adding much.

Outputs
    board.duckdb                         all tables (git-ignored)
    data/interim/board_seat.parquet      person x company (the bipartite table)
    data/interim/edge_company.parquet    company-company edges
    data/interim/edge_director.parquet   director-director edges
    data/interim/dim_director.parquet    people, with display names
    data/interim/dim_company.parquet     companies, with board counts
"""
from __future__ import annotations

import re
from pathlib import Path

import duckdb

import config


def latest_raw() -> Path:
    files = sorted(config.RAW.glob("insider_directors_*.parquet"))
    if not files:
        raise SystemExit("No raw file found. Run `make pull` first.")
    return files[-1]


SUFFIXES = {"JR", "SR", "II", "III", "IV", "MD", "PHD"}


def display_name(raw: str) -> str:
    """SEC stores names as 'LAST FIRST MIDDLE'. Turn that into 'First Middle Last'.

    Imperfect for compound surnames, so the raw form is kept alongside it.
    """
    parts = re.sub(r"[.,]", " ", raw or "").split()
    if len(parts) < 2:
        return (raw or "").title()
    suffix = [p for p in parts[1:] if p.upper() in SUFFIXES]
    rest = [p for p in parts[1:] if p.upper() not in SUFFIXES]
    name = " ".join(rest + [parts[0]] + suffix)
    return name.title()


def main() -> None:
    raw = latest_raw()
    print(f"Building from {raw.name}")
    params = {
        "raw_parquet": raw.as_posix(),
        "universe_csv": (config.REFERENCE / "universe.csv").as_posix(),
        "entity_pattern": config.ENTITY_PATTERN,
        "active_months": config.ACTIVE_MONTHS,
    }
    con = duckdb.connect(str(config.DB_PATH))
    for sql_file in sorted(config.SQL_DIR.glob("*.sql")):
        con.execute(sql_file.read_text().format(**params))
        print(f"  ran {sql_file.name}")

    con.create_function("display_name", display_name, ["VARCHAR"], "VARCHAR")
    con.execute(
        "CREATE OR REPLACE TABLE dim_director AS "
        "SELECT *, display_name(owner_name_raw) AS director_name FROM dim_director"
    )

    config.INTERIM.mkdir(parents=True, exist_ok=True)
    for table in ["board_seat", "edge_company", "edge_director", "dim_director", "dim_company"]:
        con.execute(
            f"COPY {table} TO '{(config.INTERIM / f'{table}.parquet').as_posix()}' (FORMAT parquet)"
        )

    w = con.execute("SELECT window_start, window_end FROM window_bounds").fetchone()
    stats = con.execute("""
        SELECT
          (SELECT count(*) FROM board_seat)                                   AS seats,
          (SELECT count(*) FROM dim_director)                                 AS people,
          (SELECT count(*) FROM dim_director WHERE n_boards >= 2)             AS multi_board_people,
          (SELECT count(*) FROM dim_company WHERE n_directors_found > 0)      AS companies_with_seats,
          (SELECT count(*) FROM edge_company)                                 AS company_edges,
          (SELECT count(*) FROM stg_director_filing WHERE looks_like_entity)  AS entity_rows_dropped
    """).fetchone()
    print(f"Active-seat window ({config.ACTIVE_MONTHS} months): {w[0]:%Y-%m-%d} to {w[1]:%Y-%m-%d}")
    print("Seats {:,} | people {:,} | on 2+ boards {:,} | companies {:,} | "
          "company links {:,} | entity rows dropped {:,}".format(*stats))
    con.close()


if __name__ == "__main__":
    main()

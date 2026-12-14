# One command per pipeline stage. Run `make all` for the whole thing.
# SEC asks automated clients to identify themselves, so set this first:
#   export SEC_USER_AGENT="Your Name your.email@example.com"
PY ?= python3

.PHONY: all universe pull build analyze render spotcheck test clean

all: universe pull build analyze render

universe:          ## S&P 500 list + SIC codes, financials removed
	$(PY) scripts/pull_universe.py

pull:              ## SEC Forms 3/4/5, last 8 quarters, directors of universe only
	$(PY) scripts/pull_insider.py

build:             ## DuckDB: bipartite table, company and director networks
	$(PY) scripts/build_network.py

analyze:           ## metrics, random baseline, charts, Gephi files
	$(PY) scripts/analyze.py

render:            ## Gephi Toolkit map + interactive web page (needs Java 17+)
	$(PY) scripts/render.py

spotcheck:         ## compare 20 boards against their latest proxy statements
	$(PY) scripts/spotcheck.py

test:              ## runs the pipeline on synthetic data (no network needed)
	$(PY) -m pytest -q tests

clean:
	rm -f data/raw/*.parquet data/interim/* board.duckdb

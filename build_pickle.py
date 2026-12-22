"""Build the dashboard's data file from the Excel workbook.

    python build_pickle.py                 newest *Competitors*.xlsx in Data -> Data/competitor_data.pkl
    python build_pickle.py "other.xlsx"    use this workbook instead

It also writes Data/competitor_data.txt, the same data as text for Render's free plan.
"""
from __future__ import annotations

import sys
from pathlib import Path

from competitors import config, data, schema


def main() -> None:
    workbook = Path(sys.argv[1]) if len(sys.argv) > 1 else config.workbook_path()
    print(f"Reading {workbook.name} ...")
    schema.save(schema.make_bundle(data.build(workbook), workbook.name), config.PICKLE)
    tables = schema.load()["tables"]
    print(f"Wrote {config.PICKLE}")
    for name, df in tables.items():
        print(f"  {name}: {len(df):,} rows")
    text = schema.to_text(config.PICKLE.read_bytes())
    config.DATA_TEXT.write_text(text, encoding="ascii")
    print(f"Wrote {config.DATA_TEXT} ({len(text) / 1000:,.0f} KB of at most {config.SECRET_LIMIT / 1000:,.0f} KB)")
    if len(text) > config.SECRET_LIMIT:
        print("WARNING: too large for a Render secret file. Use a paid service with a disk (docs/deploy-render.md).")


if __name__ == "__main__":
    main()

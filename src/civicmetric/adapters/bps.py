"""Adapter for Indonesia BPS (Badan Pusat Statistik) regional outcome CSV exports.

Supports both:
- Wide BPS tables (e.g. `Provinsi,2021,2022,2023,2024` as exported from bps.go.id)
- Long tidy tables (`region,indicator,year,value`)

Designed to pair regional welfare outcomes (poverty rate, IPM/HDI, stunting, road quality)
with `panel_difference_in_differences` for causal policy evaluation.
"""

from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import dataclass
from pathlib import Path
import re

from ..schemas import parse_currency

_YEAR_RE = re.compile(r"^(19|20)\d{2}$")


@dataclass(frozen=True)
class BPSIndicatorRow:
    """Single regional indicator observation from BPS."""

    region: str
    indicator: str
    year: int
    value: float
    source_url: str = ""


def load_bps_csv(
    path: Path | str,
    indicator_name: str = "bps_indicator",
    source_url: str = "https://www.bps.go.id/",
) -> list[BPSIndicatorRow]:
    """Parse a wide or long BPS regional indicator CSV file into BPSIndicatorRow items."""
    p = Path(path)
    rows: list[BPSIndicatorRow] = []

    with p.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return rows

        fields = [fn.strip() for fn in reader.fieldnames if fn]
        year_cols = [fn for fn in fields if _YEAR_RE.match(fn)]

        if year_cols:
            # Wide BPS export: first non-year column is region
            region_col = next((fn for fn in fields if fn not in year_cols), fields[0])
            for raw in reader:
                region = (raw.get(region_col) or "").strip()
                if not region:
                    continue
                for ycol in year_cols:
                    val = parse_currency(raw.get(ycol))
                    if val is None:
                        continue
                    rows.append(
                        BPSIndicatorRow(
                            region=region,
                            indicator=indicator_name,
                            year=int(ycol),
                            value=val,
                            source_url=source_url,
                        )
                    )
        else:
            # Long format: region/provinsi, indicator/indikator, year/tahun, value/nilai
            for raw in reader:
                low = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
                region = low.get("region") or low.get("provinsi") or low.get("wilayah") or ""
                ind = low.get("indicator") or low.get("indikator") or indicator_name
                yr_txt = low.get("year") or low.get("tahun") or ""
                val = parse_currency(low.get("value") or low.get("nilai"))
                if not region or not _YEAR_RE.match(yr_txt) or val is None:
                    continue
                rows.append(
                    BPSIndicatorRow(
                        region=region,
                        indicator=ind,
                        year=int(yr_txt),
                        value=val,
                        source_url=low.get("source_url") or source_url,
                    )
                )

    return rows


def bps_series_by_region(
    rows: list[BPSIndicatorRow],
    indicator: str | None = None,
) -> dict[str, dict[int, float]]:
    """Group BPS indicator rows into `{region: {year: value}}` time series for panel DiD."""
    grouped: dict[str, dict[int, float]] = defaultdict(dict)
    target_ind = indicator.strip().lower() if indicator else None
    for r in rows:
        if target_ind and r.indicator.strip().lower() != target_ind:
            continue
        grouped[r.region][r.year] = r.value
    return dict(grouped)

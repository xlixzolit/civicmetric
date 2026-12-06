# civicmetric

[![CI](https://github.com/xlixzolit/civicmetric/actions/workflows/ci.yml/badge.svg)](https://github.com/xlixzolit/civicmetric/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/civicmetric.svg)](https://pypi.org/project/civicmetric/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**Open-source, zero-dependency Python toolkit for quantitative public fiscal auditing, technocratic competency scoring, causal policy evaluation, and conflict-of-interest network analysis.**

`civicmetric` bridges the gap between procurement red-flag tools (such as OCDS engines) and institutional governance analysis. It unifies **public budget & tender econometrics**, **official competency alignment**, **causal policy outcome evaluation**, **wealth disclosure anomalies**, and **actor–vendor graph analysis** into a single deterministic, auditable Python library and CLI.

> **Methodology Disclaimer:** `civicmetric` computes statistical anomaly indicators and structural risk scores from public records to guide human, journalistic, and academic verification. Output flags are **not** legal proof of wrongdoing.

---

## Architecture & Mathematical Foundations

| Module | Core Question | Mathematical & Econometric Methods |
|---|---|---|
| `technocracy` | Do officials match the agency's technical mandate? | Mandate–domain overlap, career depth & relevance ratio, degree weighting, and **time-aligned program accreditation/ranking at enrollment year** |
| `policy` | Did programs deliver real outcomes efficiently? | Target attainment, budget execution efficiency, **Goodhart's Law guard** (`administrative_output` capped & down-weighted vs `independent_outcome`), and **Difference-in-Differences (DiD)**: $(\bar{Y}_{T,1}-\bar{Y}_{T,0})-(\bar{Y}_{C,1}-\bar{Y}_{C,0})$ |
| `network` | Are there structural nepotism, cartel, or capture risks? | **Dijkstra risk-weighted shortest path**, **closed-loop conflict triangles**, Brandes betweenness centrality, **Label Propagation community detection**, **Fazekas–Wachs bipartite buyer–supplier lock-in**, `REVOLVING_DOOR`, & deliberation openness |
| `background` | Are there verified adverse audit/legal/ethics records? | Evidence-linked weighted risk flags (unsourced claims discounted; missing data yields `0%` completeness rather than inflating scores) |
| `wealth` | Is pre- vs post-tenure wealth growth anomalous? | **Unexplained net inflow** $W_1 - W_0(1+r)^t - s \cdot I_{\text{official}}$, CAGR, cash/debt composition surges, multi-year YoY jump detection, & peer Z-score |
| `fiscal` | Are cash flows or tenders statistically irregular? | Benford 1st & 2nd digit (micro-data guarded), **Last-Two-Digits rounding**, **McCrary-style Threshold Bunching** (preset Indonesia Perpres 16/2018 & 12/2021: Rp200M / Rp100M), **Single Bidding**, participation drop-off, short submission windows, HHI, Q4 spikes, & thin HPS saving |

### Aggregation & Robustness (OECD/JRC Best Practices)
- **Non-Compensatory Weighted Geometric Mean:** $\exp\left(\frac{\sum w_i \ln(\max(1, S_i))}{\sum w_i}\right)$ prevents high administrative scores from masking severe fiscal or legal red flags (reported alongside Linear average).
- **Hard Veto Risk Cap:** Automatically caps the risk tier when critical verified flags (`legal_conviction`, `procurement_blacklist`, or compound `threshold_bunching + monopoly`) occur.
- **Data Completeness / Confidence Score (0–100%):** Explicitly separates *"clean"* from *"missing public data"*.
- **Monte Carlo Perturbation Sensitivity:** Perturbs module weights (±25% across 200 trials) to test tier stability.

---

## Native Open-Data Adapters

- **Indonesia DJPK Kemenkeu APBD (`.xls` SpreadsheetML XML):** Directly parses regional budget exports downloaded from `djpk.kemenkeu.go.id` without external dependencies (including scientific notation for >IDR 100T provincial budgets).
- **Indonesia LPSE / SIRUP LKPP (`civicmetric lpse`):** Parses electronic procurement CSV/JSON exports (`nilai_hps`, `nilai_kontrak`, `jumlah_peserta`, `peserta_menawar`, `metode_pemilihan`) directly into Perpres PBJ bunching, single-bidding, and bipartite lock-in audits.
- **Indonesia BPS Regional Outcomes (`civicmetric.adapters.bps`):** Parses wide `bps.go.id` and long tidy CSV tables into `{region: {year: value}}` series for multi-period **Panel Difference-in-Differences** with parallel-trends diagnostics.
- **Open Contracting Data Standard (OCDS JSON):** Parses standard international `releases[]` out of the box.

---

## Installation

Requires Python 3.10+. **Zero external runtime dependencies.**

```bash
pip install civicmetric
```

For local editable installation from source:

```bash
pip install -e .
```

---

## Quickstart (CLI)

```bash
# 1. Full 6-module institutional governance audit
civicmetric audit examples/indonesia_public_demo/agency_bundle.json --format markdown

# 2. Official DJPK Kemenkeu APBD SpreadsheetML (.xls) audit
civicmetric djpk examples/indonesia_public_demo/djpk_apbd_2024_sample.xls \
  --entity "DJPK APBD 2024" -o report_apbd.md

# 3. Indonesia LPSE / SIRUP procurement audit (CSV or JSON)
civicmetric lpse examples/indonesia_public_demo/lpse_sample.csv --entity "Dinas PUPR"

# 4. International OCDS JSON procurement audit
civicmetric ocds examples/indonesia_public_demo/ocds_sample.json --entity "OCDS City Works"

# 5. Generic CSV procurement / cash-flow audit
civicmetric fiscal examples/indonesia_public_demo/budget_sample.csv --format json
```

### Example Output (`civicmetric ocds`)

```markdown
# CivicMetric Audit Report: OCDS City Works

- **Composite Score (geometric):** `5.00 / 100` (`high_risk`)
- **Aggregation Comparison:** Geometric `5.00` vs Linear `5.00`
- **Data Confidence / Completeness:** `77.5%`
- **Hard Veto Risk Cap Active:** `critical_module_failure:fiscal(5.0), compound_procurement_capture:bunching+monopoly`
- **Sensitivity (±25% weight perturbation, n=200):** range `5.00–5.00` (sd=0.00, tier_stable=True)

## Module Breakdown

| Module | Score (/100) | Completeness | Weight | Flags |
|---|---:|---:|---:|---|
| `fiscal` | 5.00 | 78% | 0.20 | high_vendor_concentration(hhi=10000), repeated_thin_hps_saving(3/3), threshold_bunching_below_200000000(3_vs_0) (+2 more) |
```

---

## Quickstart (Python API)

```python
from civicmetric import (
    EducationRecord,
    FiscalTransaction,
    OfficialProfile,
    compute_composite_index,
    difference_in_differences,
    evaluate_fiscal_audit,
    evaluate_technocracy,
    parse_currency,
    to_markdown,
)

officials = [
    OfficialProfile(
        official_id="OFF-01",
        name="Director A",
        institution="Public Works",
        role="Director",
        institution_domains=("civil_engineering", "urban_planning"),
        education_fields=("civil_engineering",),
        education_level="master",
        relevant_years=11,
        total_career_years=13,
        education_records=(
            EducationRecord(
                institution_name="Institut Teknologi Bandung",
                program_name="Civil Engineering",
                enrollment_year=2008,
                accreditation_tier="A",
                program_rank_percentile=98.0,
                ranking_source_url="https://banpt.or.id/",
            ),
        ),
        source_url="https://example.go.id/profile/off-01",
    )
]

txs = [
    FiscalTransaction(
        tx_id="TX-01",
        institution="Public Works",
        region="West Java",
        category="road",
        amount=parse_currency("Rp 196.000.000") or 0.0,
        month=11,
        vendor_id="VND-1",
        hps_estimate=parse_currency("Rp 198.000.000"),
        bidder_count=1,
        submission_days=3,
        source_url="https://example.go.id/lpse/tx-01",
    )
]

did_effect = difference_in_differences(
    treat_pre=62.0, treat_post=78.0, control_pre=61.0, control_post=66.0
)

result = compute_composite_index(
    entity_name="Public Works Demo",
    modules=[evaluate_technocracy(officials), evaluate_fiscal_audit(txs)],
)
print(to_markdown(result))
```

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
# or with pytest:
pytest -v
```

---

## AI Agent Integration (MCP Server) & Web Calculator

- **Live 100% Client-Side Web Calculator:** https://xlixzolit.github.io/civicmetric-web/ (zero server, zero database, runs offline in browser)
- **Built-in Zero-Dependency MCP Server (`civicmetric-mcp`):** Connect Claude Desktop, Cursor, Antigravity, or any MCP-compatible AI agent directly to `civicmetric`'s audit, ex-ante screening, LHKPN, and entity-resolution tools:

```json
{
  "mcpServers": {
    "civicmetric": {
      "command": "civicmetric-mcp"
    }
  }
}
```

---

## Contributing

Contributions are welcome—especially open-data adapters for national/regional procurement and budget portals, econometric tests, and case-study notebooks. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License & Legal Notice

MIT License — see [LICENSE](LICENSE). For responsible use, statutory compliance boundaries (UU KIP, UU PDP, UU ITE, KUHP), and screening disclaimers, see [LEGAL.md](LEGAL.md).

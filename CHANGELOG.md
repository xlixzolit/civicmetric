# Changelog

All notable changes to `civicmetric` are documented in this file.

## [0.4.0] - 2026-12-06

### Added
- **Entity Resolution (`civicmetric.entity`):** Zero-dependency Indonesian company (`PT`/`CV`/`UD`/`Tbk`) and official title (`Dr.`/`Ir.`/`H.`/`M.T.`) canonical matching.
- **ANSI Terminal Report (`civicmetric.report.to_terminal`):** High-contrast Unicode bars and boxes with `NO_COLOR` support.
- **APBN Kemenkeu & UU KIP Registry Adapters (`civicmetric.adapters.apbn`, `civicmetric.adapters.registry`):** Parsers for central-government APBN (`civicmetric apbn`), e-Announcement LHKPN (`civicmetric lhkpn`), LKPP Vendor Blacklist, Supreme Court (MA) verdicts, and `*.go.id` leadership rosters, with explicit `verifiability` provenance tiers (`verified_fiscal`, `verified_judicial`, `verified_registry`, `institutional_roster`, `self_reported`).
- **Collusion & Price Benchmarks (`civicmetric.fiscal`):** `detect_bid_rotation` cartel ring detector and `benchmark_unit_prices` historical/reference markup detector.
- **Ex-Ante Corruption Prevention (`civicmetric.prevention`, `civicmetric screen`):** Pre-tender RUP/SIRUP gate (`PASS`/`REVIEW`/`HOLD`) and pre-appointment conflict-of-interest & technocracy gate.
- **Mathematical Optimization (`civicmetric.optimize`, `civicmetric optimize`):** Exact 0/1 Knapsack `optimize_audit_allocation` under finite auditor hours and `simulate_budget_reallocation` sensitivity model.
- **Individual-inside-Institution Screening (`civicmetric.individuals`, `civicmetric.technocracy`):** Institution roster credential integrity checks (unaccredited campuses, non-degree member share, missing S1 records), cross-registry auto-matcher, PPK/official repeat-award tracker, and LHKPN peer-group benchmark.
- **Bootstrap Confidence Interval (`civicmetric.policy`):** Non-parametric bootstrap CI added to `panel_difference_in_differences`.
- **Zero-Dependency MCP Server (`civicmetric-mcp`):** Stdio JSON-RPC 2.0 Model Context Protocol server exposing 6 audit/screening/optimization tools directly to AI agents.
- **Legal Notice (`LEGAL.md`):** Clear responsible-use boundaries and Indonesian statutory compliance guide.

### Fixed
- `wealth.py`: Blended expected return for declared `securities_value` (entrepreneur/asset-rich officials) and annualized multi-year snapshot gaps so multi-year spans are not misflagged as single-year jumps.

## [0.3.0] - 2026-12-05

### Added
- **Indonesia LPSE / SIRUP LKPP Procurement Adapter (Closes #1):** Added zero-dependency `load_lpse_procurement` (`civicmetric.adapters.lpse`) supporting CSV & JSON exports and wired `civicmetric lpse <file>` CLI (running both econometric fiscal audit and Fazekas–Wachs bipartite supplier lock-in detection).
- **BPS Regional Outcome Adapter & Multi-Period Panel DiD (Closes #2):** Added `load_bps_csv` & `bps_series_by_region` (`civicmetric.adapters.bps`) for both wide `bps.go.id` tables and long tidy CSVs, paired with `panel_difference_in_differences` in `civicmetric.policy` featuring a pre-treatment parallel-trends diagnostic.

## [0.2.2] - 2026-12-05

### Added
- **Thin/Remote (3T) Market HHI Calibration (Closes #3):** `vendor_concentration_hhi` and `evaluate_fiscal_audit` now accept `local_supplier_count` (`N_suppliers`), normalizing HHI against the theoretical competitive floor `10,000 / N_suppliers` to prevent false-positive monopoly & Hard Veto flags in thin local markets.

## [0.2.1] - 2026-12-05

### Fixed
- `parse_currency`: preserve scientific notation (e.g., `1.4413836790102E+14`) emitted by DJPK Kemenkeu SpreadsheetML `.xls` exports for provincial budgets exceeding IDR 100 Trillion (West Java, Central Java, East Java).

## [0.2.0] - 2026-12-05

### Added
- **Fiscal & Procurement Econometrics (`civicmetric.fiscal`):**
  - McCrary-style threshold bunching detector (`detect_threshold_bunching`) with Indonesian Perpres 16/2018 & 12/2021 presets (`Rp 100,000,000` consulting, `Rp 200,000,000` goods/works).
  - Single-bidding rate, registered-to-active bidder participation drop-off, short submission window, and thin HPS saving (`< 2%`) indicators.
  - Benford's Law second-digit (`benford_second_digit_test`) and last-two-digits rounding (`last_two_digits_rounding_test`) tests, plus `data_granularity="aggregate"` guard to prevent macro-budget false positives.
- **Open-Data Adapters (`civicmetric.adapters`):**
  - Native zero-dependency parser for Indonesia's official **DJPK Kemenkeu APBD** SpreadsheetML (`.xls`) exports (`civicmetric djpk`).
  - Native parser for international **Open Contracting Data Standard (OCDS)** JSON release packages (`civicmetric ocds`).
- **Causal Policy Evaluation (`civicmetric.policy`):**
  - Canonical `difference_in_differences` estimator and Goodhart's Law guard separating `administrative_output` from `independent_outcome`.
- **Network & Wealth Upgrades (`civicmetric.network`, `civicmetric.wealth`, `civicmetric.technocracy`):**
  - Dijkstra risk-weighted shortest path, closed-loop conflict triangles, Label Propagation community detection, Fazekas–Wachs bipartite buyer–supplier lock-in, and `REVOLVING_DOOR` edges.
  - Unexplained net wealth inflow ($W_1 - W_0(1+r)^t - s \cdot I$), cash/debt surge flags, and multi-year `WealthSnapshot` trajectory jump detection.
  - Time-aligned `EducationRecord` scoring program accreditation/ranking at enrollment year.
- **Aggregation & CLI (`civicmetric.composite`, `civicmetric.cli`):**
  - Non-compensatory Weighted Geometric Mean alongside Linear comparison and Hard Veto risk-tier caps.
  - CLI `-v/--version` and `-o/--output` flags, plus PyPI OIDC Trusted Publisher workflow.

## [0.1.0] - 2026-12-05

### Added
- Initial 6-module core architecture (`technocracy`, `policy`, `network`, `background`, `wealth`, `fiscal`), Indonesian Rupiah currency parser, Monte Carlo weight perturbation sensitivity analysis, data completeness scoring, and Markdown/JSON report generators.

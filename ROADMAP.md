# civicmetric Roadmap (CLI & Library Only)

`civicmetric` is intentionally **CLI-first and library-only** (no web GUI) with zero external runtime dependencies.

## Completed (`v0.1.0` – `v0.4.0`)
- 6 core mathematical modules: `technocracy` (incl. institution roster credential integrity), `policy` (Goodhart guard + DiD + Panel DiD with parallel-trends & Bootstrap CI), `network` (Dijkstra risk distance, triangles, Brandes betweenness, Label Propagation communities, bipartite buyer–supplier lock-in, `REVOLVING_DOOR`), `background`, `wealth` (securities-aware unexplained net inflow, annualized multi-year snapshots), and `fiscal` (Benford D1/D2, rounding, Perpres PBJ Rp100M/Rp200M bunching, single-bidding, 3T thin-market HHI, Q4 spikes, Bid-Rotation Cartel Detector, Unit-Price Reference Benchmark).
- Non-compensatory Weighted Geometric Mean + Hard Veto Risk Cap + Monte Carlo sensitivity + completeness & `verifiability` tiers.
- Native open-data adapters: DJPK APBD (`.xls`), APBN Kemenkeu (`civicmetric apbn`), LPSE/SIRUP (`civicmetric lpse`), BPS, OCDS, e-LHKPN (`civicmetric lhkpn`), LKPP Blacklist, Supreme Court (MA) verdicts, and `*.go.id` rosters.
- Ex-Ante Corruption Prevention (`civicmetric screen`), Optimal Audit Allocation 0/1 Knapsack & Budget Reallocation (`civicmetric optimize`), Individual-inside-Institution screening (`individuals.py`), Entity Resolution (`entity.py`), ANSI terminal reports, `LEGAL.md`, and zero-dependency MCP Server (`civicmetric-mcp`).

## Planned (`v0.5.0` – `v1.0.0`)
1. **514-Regency Empirical Expansion:** Pair DJPK APBD data across all 514 Indonesian regencies/cities with BPS poverty/HDI outcomes using `panel_difference_in_differences` + Bootstrap CI.
2. **Web Single-Source Sync (Later):** Evaluate running `civicmetric` directly in-browser via Pyodide/WebAssembly (or shared test vectors) so `civicmetric-web` stays automatically in sync with the Python core.

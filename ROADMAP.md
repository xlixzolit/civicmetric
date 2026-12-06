# civicmetric Roadmap (CLI & Library Only)

`civicmetric` is intentionally **CLI-first and library-only** (no web GUI) with zero external runtime dependencies.

## Completed (`v0.1.0` – `v0.3.0`)
- 6 core mathematical modules: `technocracy`, `policy` (Goodhart guard + DiD + Panel DiD with parallel-trends diagnostic), `network` (Dijkstra risk distance, triangles, Brandes betweenness, Label Propagation communities, bipartite buyer–supplier lock-in, `REVOLVING_DOOR`), `background`, `wealth` (unexplained net inflow, cash/debt surges, multi-year snapshots), and `fiscal` (Benford D1/D2, last-two-digits, Perpres PBJ Rp100M/Rp200M threshold bunching, single-bidding, participation drop-off, short windows, 3T thin-market HHI calibration, Q4 spikes).
- Non-compensatory Weighted Geometric Mean + Hard Veto Risk Cap + Monte Carlo sensitivity + completeness score.
- Native open-data adapters: DJPK Kemenkeu APBD (`.xls` SpreadsheetML), Indonesia LPSE/SIRUP (CSV/JSON), Indonesia BPS (wide/long CSV), and international OCDS JSON.

## Planned (`v0.4.0` – `v1.0.0`)
1. **Entity Resolution:** Fuzzy/canonical matching for official and company names across procurement, beneficial ownership, and wealth disclosures.
2. **Public Official & Registry Adapters (UU KIP compliant):** Structured parsers for official `*.go.id` leadership rosters, e-LHKPN summaries, Supreme Court verdict directory, and LKPP vendor blacklists (evidence-linked via `source_url`).
3. **Collusion & Price Benchmarks:** Bid-rotation cartel detector and historical unit-price reference benchmarking.
4. **Ex-Ante Corruption Prevention (`civicmetric screen`):**
   - Pre-tender RUP/SIRUP gate (flagging contract splitting, compressed windows, and inflated ceilings before bidding opens).
   - Pre-appointment conflict-of-interest & technocracy fit check.
5. **Anti-Corruption Mathematical Optimization (`civicmetric optimize`):**
   - **Optimal Audit Allocation:** Knapsack / linear optimization maximizing expected recovered risk ($\sum \text{Risk}_i \times \text{Value}_i$) under finite auditor capacity.
   - **Budget Reallocation Simulator:** Quantitative sensitivity modeling of shifting routine overhead into productive capital expenditure.
6. **Causal & Statistical Hardening:** Bootstrap confidence intervals for Panel DiD and expansion of empirical DJPK audits to all 514 Indonesian regencies/cities paired with BPS outcomes.
7. **Web Single-Source Sync (Later):** Evaluate running `civicmetric` directly in-browser via Pyodide/WebAssembly (or shared test vectors) so `civicmetric-web` stays automatically in sync with the Python core.

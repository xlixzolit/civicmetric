"""Module 3: Nepotism & Relation Graph — Dijkstra risk distance, triangles, centrality & deliberation."""

from __future__ import annotations

from collections import defaultdict, deque
import heapq
from typing import Iterable

from .schemas import FiscalTransaction, ModuleScore, RelationEdge, collect_sources

_RELATION_RISK_WEIGHTS: dict[str, float] = {
    "FAMILY": 1.00,
    "REVOLVING_DOOR": 0.95,
    "VENDOR_LINK": 0.90,
    "POLITICAL": 0.65,
    "FORMER_COLLEAGUE": 0.40,
    "ALUMNI": 0.25,
    "DELIBERATION": 0.20,
    "PUBLIC_CONSULTATION": 0.00,  # Open/independent consultation reduces capture risk
}


def build_adjacency(edges: Iterable[RelationEdge]) -> dict[str, list[tuple[str, RelationEdge]]]:
    """Build an undirected adjacency list from relation edges."""
    adj: dict[str, list[tuple[str, RelationEdge]]] = defaultdict(list)
    for e in edges:
        adj[e.source_id].append((e.target_id, e))
        adj[e.target_id].append((e.source_id, e))
    return dict(adj)


def shortest_path_distance(
    adj: dict[str, list[tuple[str, RelationEdge]]],
    start: str,
    target: str,
) -> int | None:
    """Unweighted BFS shortest path hop distance between two nodes."""
    if start == target:
        return 0
    if start not in adj or target not in adj:
        return None
    visited = {start}
    queue: deque[tuple[str, int]] = deque([(start, 0)])
    while queue:
        node, dist = queue.popleft()
        for nbr, _ in adj.get(node, []):
            if nbr == target:
                return dist + 1
            if nbr not in visited:
                visited.add(nbr)
                queue.append((nbr, dist + 1))
    return None


def weighted_risk_distance(
    adj: dict[str, list[tuple[str, RelationEdge]]],
    start: str,
    target: str,
) -> float | None:
    """Dijkstra shortest risk-weighted distance between two nodes.

    Stronger nepotism/vendor links have lower traversal cost (1 / risk_weight),
    so FAMILY (cost 1.0) is much closer than ALUMNI (cost 4.0).
    PUBLIC_CONSULTATION edges are ignored as conflict paths.
    """
    if start == target:
        return 0.0
    if start not in adj or target not in adj:
        return None

    dist: dict[str, float] = {start: 0.0}
    heap: list[tuple[float, str]] = [(0.0, start)]

    while heap:
        d, node = heapq.heappop(heap)
        if d > dist.get(node, float("inf")):
            continue
        if node == target:
            return round(d, 3)
        for nbr, edge in adj.get(node, []):
            rel = edge.relation_type.upper()
            rw = _RELATION_RISK_WEIGHTS.get(rel, 0.35) * max(0.0, edge.weight)
            if rw <= 0.0:
                continue
            cost = 1.0 / rw
            nd = d + cost
            if nd < dist.get(nbr, float("inf")):
                dist[nbr] = nd
                heapq.heappush(heap, (nd, nbr))
    return None


def detect_conflict_triangles(
    adj: dict[str, list[tuple[str, RelationEdge]]],
    official_ids: set[str],
    sensitive_targets: set[str],
) -> list[tuple[str, str, str]]:
    """Detect closed 3-node triangles (cliques) involving at least one official and one sensitive target."""
    # Build risk-only neighbor sets (exclude open public consultations)
    risk_nbrs: dict[str, set[str]] = defaultdict(set)
    for u, links in adj.items():
        for v, edge in links:
            if edge.relation_type.upper() != "PUBLIC_CONSULTATION":
                risk_nbrs[u].add(v)

    triangles: set[tuple[str, str, str]] = set()
    for u in sorted(risk_nbrs):
        for v in risk_nbrs[u]:
            if v <= u:
                continue
            common = risk_nbrs[u] & risk_nbrs[v]
            for w in common:
                if w <= v:
                    continue
                tri = (u, v, w)
                tri_set = set(tri)
                if (tri_set & official_ids) and (tri_set & sensitive_targets):
                    triangles.add(tri)
    return sorted(triangles)


def brandes_betweenness_centrality(
    adj: dict[str, list[tuple[str, RelationEdge]]],
) -> dict[str, float]:
    """Compute normalized betweenness centrality (Brandes algorithm) on undirected graph."""
    nodes = list(adj.keys())
    cb: dict[str, float] = {v: 0.0 for v in nodes}
    n = len(nodes)
    if n <= 2:
        return cb

    for s in nodes:
        stack: list[str] = []
        pred: dict[str, list[str]] = {w: [] for w in nodes}
        sigma: dict[str, float] = {w: 0.0 for w in nodes}
        sigma[s] = 1.0
        dist: dict[str, int] = {w: -1 for w in nodes}
        dist[s] = 0
        queue: deque[str] = deque([s])

        while queue:
            v = queue.popleft()
            stack.append(v)
            for w, _ in adj.get(v, []):
                if dist[w] < 0:
                    queue.append(w)
                    dist[w] = dist[v] + 1
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    pred[w].append(v)

        delta: dict[str, float] = {w: 0.0 for w in nodes}
        while stack:
            w = stack.pop()
            for v in pred[w]:
                if sigma[w] > 0:
                    delta[v] += (sigma[v] / sigma[w]) * (1.0 + delta[w])
            if w != s:
                cb[w] += delta[w]

    norm = (n - 1) * (n - 2)
    return {v: round(val / norm, 4) for v, val in cb.items()}


def detect_communities_label_propagation(
    adj: dict[str, list[tuple[str, RelationEdge]]],
    max_iter: int = 20,
) -> dict[str, list[str]]:
    """Deterministic zero-dependency Label Propagation community detection.

    Groups tightly connected clusters (e.g. closed procurement/patronage rings).
    """
    nodes = sorted(adj.keys())
    labels: dict[str, str] = {n: n for n in nodes}

    for _ in range(max_iter):
        changed = False
        for node in nodes:
            nbr_weights: dict[str, float] = defaultdict(float)
            for nbr, edge in adj.get(node, []):
                if edge.relation_type.upper() == "PUBLIC_CONSULTATION":
                    continue
                nbr_weights[labels[nbr]] += max(0.1, edge.weight)
            if not nbr_weights:
                continue
            best_label = sorted(nbr_weights.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            if best_label != labels[node]:
                labels[node] = best_label
                changed = True
        if not changed:
            break

    groups: dict[str, list[str]] = defaultdict(list)
    for node, lbl in labels.items():
        groups[lbl].append(node)
    return {lbl: sorted(members) for lbl, members in groups.items() if len(members) >= 2}


def analyze_bipartite_procurement_graph(transactions: Iterable[FiscalTransaction]) -> dict:
    """Build a Fazekas & Wachs bipartite Buyer-Supplier graph from transactions.

    Measures buyer neighborhood sparsity / supplier lock-in (exclusive repeated contracting).
    """
    buyer_vendors: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    vendor_buyers: dict[str, set[str]] = defaultdict(set)

    for tx in transactions:
        if tx.vendor_id and tx.amount > 0:
            buyer_vendors[tx.institution][tx.vendor_id] += tx.amount
            vendor_buyers[tx.vendor_id].add(tx.institution)

    if not buyer_vendors:
        return {"buyer_count": 0, "vendor_count": 0, "exclusive_lockin_buyers": [], "mean_top_share": 0.0}

    top_shares: list[float] = []
    lockin_buyers: list[dict] = []
    for buyer, vmap in buyer_vendors.items():
        total = sum(vmap.values())
        if total <= 0:
            continue
        top_v, top_amt = max(vmap.items(), key=lambda kv: kv[1])
        share = top_amt / total
        top_shares.append(share)
        if len(vmap) <= 3 and share >= 0.70:
            lockin_buyers.append(
                {
                    "buyer": buyer,
                    "unique_vendors": len(vmap),
                    "top_vendor": top_v,
                    "top_vendor_share": round(share * 100.0, 2),
                }
            )

    return {
        "buyer_count": len(buyer_vendors),
        "vendor_count": len(vendor_buyers),
        "exclusive_lockin_buyers": lockin_buyers,
        "mean_top_share": round(sum(top_shares) / len(top_shares), 4) if top_shares else 0.0,
    }


def evaluate_network_risk(
    edges: Iterable[RelationEdge],
    official_ids: Iterable[str],
    high_ranking_or_vendor_ids: Iterable[str],
    verified_clean: bool = False,
    transactions: Iterable[FiscalTransaction] | None = None,
) -> ModuleScore:
    """Evaluate nepotism / conflict-of-interest & deliberation capture risk across a relation graph.

    Higher score (closer to 100) = lower conflict-of-interest risk.
    When `edges` is empty, `transactions` has no vendor graph, and `verified_clean=False`,
    completeness is 0.0 so missing network data does not artificially inflate the composite score.
    """
    edge_list = list(edges)
    tx_list = list(transactions) if transactions is not None else []
    bipartite = analyze_bipartite_procurement_graph(tx_list) if tx_list else {
        "buyer_count": 0,
        "vendor_count": 0,
        "exclusive_lockin_buyers": [],
        "mean_top_share": 0.0,
    }
    has_bipartite = bipartite["vendor_count"] > 0

    officials = list(official_ids)
    official_set = set(officials)
    sensitive_targets = set(high_ranking_or_vendor_ids)

    if not officials and not has_bipartite:
        return ModuleScore(
            module="network",
            score=50.0,
            completeness=0.0,
            flags=("no_officials_for_network",),
            details={},
            sources=(),
        )

    if not edge_list and not has_bipartite and not verified_clean:
        return ModuleScore(
            module="network",
            score=50.0,
            completeness=0.0,
            flags=("no_relation_data",),
            details={"edge_count": 0, "bipartite": bipartite, "per_official": {}},
            sources=(),
        )

    sourced_ratio = (
        sum(1 for e in edge_list if e.source_url) / len(edge_list)
        if edge_list
        else (sum(1 for t in tx_list if t.source_url) / len(tx_list) if tx_list else 1.0)
    )
    completeness = (0.50 + 0.50 * sourced_ratio) if edge_list else (0.55 * sourced_ratio if has_bipartite else 0.80)

    adj = build_adjacency(edge_list)
    betweenness = brandes_betweenness_centrality(adj)
    triangles = detect_conflict_triangles(adj, official_set, sensitive_targets)
    communities = detect_communities_label_propagation(adj)

    flags: list[str] = []
    if edge_list and sourced_ratio < 1.0:
        flags.append("unsourced_relation_edges_present")

    for tri in triangles:
        flags.append(f"conflict_triangle:{'-'.join(tri)}")

    per_official: dict[str, dict] = {}
    penalties: list[float] = []

    for oid in officials:
        direct_risk = 0.0
        min_hops: int | None = None
        min_weighted_dist: float | None = None
        public_consults = 0
        closed_delibs = 0

        for nbr, edge in adj.get(oid, []):
            rel = edge.relation_type.upper()
            if rel == "PUBLIC_CONSULTATION":
                public_consults += 1
            elif rel == "DELIBERATION" and nbr in sensitive_targets:
                closed_delibs += 1

            if nbr in sensitive_targets:
                w = _RELATION_RISK_WEIGHTS.get(rel, 0.35) * edge.weight
                direct_risk += w
                if rel in {"FAMILY", "VENDOR_LINK", "REVOLVING_DOOR"}:
                    flags.append(f"{oid}:direct_{rel.lower()}_to_{nbr}")

        for target in sensitive_targets:
            if target == oid:
                continue
            d = shortest_path_distance(adj, oid, target)
            if d is not None and (min_hops is None or d < min_hops):
                min_hops = d
            wd = weighted_risk_distance(adj, oid, target)
            if wd is not None and (min_weighted_dist is None or wd < min_weighted_dist):
                min_weighted_dist = wd

        # Risk-weighted proximity penalty (stronger than raw hops)
        proximity_risk = 0.0
        if min_weighted_dist is not None and min_weighted_dist > 0:
            proximity_risk = min(38.0, 38.0 / min_weighted_dist)

        tri_count = sum(1 for tri in triangles if oid in tri)
        triangle_penalty = min(25.0, tri_count * 15.0)

        # Deliberation diversity: closed deliberation with sensitive targets & zero public consultation
        capture_penalty = 0.0
        delib_total = public_consults + closed_delibs
        delib_openness = (public_consults / delib_total) if delib_total > 0 else None
        if closed_delibs > 0 and public_consults == 0:
            capture_penalty = 12.0
            flags.append(f"{oid}:closed_deliberation_capture")

        penalty = min(
            100.0,
            direct_risk * 28.0 + proximity_risk + triangle_penalty + capture_penalty,
        )
        penalties.append(penalty)
        per_official[oid] = {
            "min_hops_to_sensitive": min_hops,
            "min_weighted_risk_distance": min_weighted_dist,
            "conflict_triangles": tri_count,
            "deliberation_openness": round(delib_openness, 3) if delib_openness is not None else None,
            "betweenness_centrality": betweenness.get(oid, 0.0),
            "risk_penalty": round(penalty, 2),
        }

    avg_penalty = (sum(penalties) / len(penalties)) if penalties else 0.0
    lockin_buyers = bipartite["exclusive_lockin_buyers"]
    lockin_penalty = 0.0
    if lockin_buyers:
        lockin_penalty = min(20.0, 12.0 * len(lockin_buyers))
        for lb in lockin_buyers:
            flags.append(
                f"bipartite_supplier_lockin:{lb['buyer']}->{lb['top_vendor']}({lb['top_vendor_share']:.0f}%)"
            )

    health_score = max(0.0, min(100.0, 100.0 - avg_penalty - lockin_penalty))

    sources = list(collect_sources(edge_list))
    for src in collect_sources(tx_list):
        if src not in sources:
            sources.append(src)

    return ModuleScore(
        module="network",
        score=round(health_score, 2),
        completeness=round(completeness, 3),
        flags=tuple(flags),
        details={
            "edge_count": len(edge_list),
            "conflict_triangles": [list(t) for t in triangles],
            "communities": communities,
            "bipartite": bipartite,
            "betweenness": betweenness,
            "per_official": per_official,
        },
        sources=tuple(sources),
    )

"""Individual-inside-Institution Screening Utilities (zero external dependencies).

Provides three focused screening capabilities for officials operating inside public institutions:
1. `match_officials_to_registries`: Cross-links official rosters (*.go.id) against e-LHKPN,
   Supreme Court (MA) verdicts, and LKPP blacklists using Indonesian title-stripped entity matching.
2. `detect_official_vendor_repeat_awards`: Detects procurement officers (PPK/Pokja/heads) who
   repeatedly award contracts to the same vendor above a concentration threshold.
3. `benchmark_lhkpn_by_peer_group`: Compares each official's wealth CAGR and delta against the
   median of their own peer group (e.g., same echelon or ministerial cohort).

All outputs are statistical screening signals for human verification — not legal proof.
"""

from __future__ import annotations

from collections import defaultdict
from statistics import median
from typing import Iterable, Mapping

from .entity import entity_similarity, normalize_person_name
from .schemas import BackgroundSignal, OfficialProfile, WealthRecord
from .wealth import compute_cagr


def _matches_official(
    official: OfficialProfile,
    candidate_id_or_name: str,
    threshold: float,
) -> bool:
    if not candidate_id_or_name:
        return False
    if official.official_id.strip().lower() == candidate_id_or_name.strip().lower():
        return True
    n1 = normalize_person_name(official.name)
    n2 = normalize_person_name(candidate_id_or_name)
    if n1 and n2 and n1 == n2:
        return True
    return entity_similarity(official.name, candidate_id_or_name, entity_type="person") >= threshold


def match_officials_to_registries(
    officials: Iterable[OfficialProfile],
    lhkpn_records: Iterable[WealthRecord] = (),
    ma_verdicts: Iterable[BackgroundSignal] = (),
    lkpp_blacklist: Iterable[BackgroundSignal] = (),
    threshold: float = 0.85,
) -> dict:
    """Link each official in an institution roster to matching LHKPN, MA verdict, and LKPP records."""
    off_list = list(officials)
    lhkpn_list = list(lhkpn_records)
    ma_list = list(ma_verdicts)
    bl_list = list(lkpp_blacklist)

    matched_profiles: list[dict] = []
    with_lhkpn = 0
    with_judicial_hit = 0

    for off in off_list:
        l_hits = [r for r in lhkpn_list if _matches_official(off, r.official_id, threshold)]
        m_hits = [s for s in ma_list if _matches_official(off, s.official_id, threshold)]
        b_hits = [s for s in bl_list if _matches_official(off, s.official_id, threshold)]

        if l_hits:
            with_lhkpn += 1
        if m_hits:
            with_judicial_hit += 1

        matched_profiles.append(
            {
                "official_id": off.official_id,
                "name": off.name,
                "institution": off.institution,
                "role": off.role,
                "education_level": off.education_level,
                "lhkpn_matches": len(l_hits),
                "ma_verdict_matches": len(m_hits),
                "lkpp_blacklist_matches": len(b_hits),
                "latest_wealth": l_hits[-1].wealth_after if l_hits else None,
                "judicial_descriptions": [s.description for s in m_hits],
                "verifiability": {
                    "profile": off.verifiability,
                    "lhkpn": "self_reported" if l_hits else "missing",
                    "judicial": "verified_judicial" if m_hits else "not_matched",
                },
            }
        )

    return {
        "total_officials": len(off_list),
        "matched_lhkpn_count": with_lhkpn,
        "matched_judicial_count": with_judicial_hit,
        "profiles": matched_profiles,
        "note": "Fuzzy name matches require human identity verification before any action.",
    }


def detect_official_vendor_repeat_awards(
    award_records: Iterable[Mapping[str, object]],
    min_awards: int = 3,
    dominance_threshold: float = 0.60,
) -> dict:
    """Flag procurement officers (PPK/Pokja/heads) who repeatedly award contracts to one vendor.

    Each item in `award_records` should have `official_id`, `vendor_id`, and `amount`.
    """
    by_official: dict[str, list[dict]] = defaultdict(list)
    for rec in award_records:
        off_id = str(rec.get("official_id") or "").strip()
        vnd_id = str(rec.get("vendor_id") or "").strip()
        amt = float(rec.get("amount") or 0.0)
        if not off_id or not vnd_id or amt <= 0:
            continue
        by_official[off_id].append({"vendor_id": vnd_id, "amount": amt})

    alerts: list[dict] = []
    for off_id, awards in by_official.items():
        if len(awards) < min_awards:
            continue
        total_val = sum(a["amount"] for a in awards)
        by_vendor_val: dict[str, float] = defaultdict(float)
        by_vendor_cnt: dict[str, int] = defaultdict(int)
        for a in awards:
            by_vendor_val[a["vendor_id"]] += a["amount"]
            by_vendor_cnt[a["vendor_id"]] += 1

        top_vendor, top_val = max(by_vendor_val.items(), key=lambda kv: kv[1])
        value_share = top_val / total_val if total_val > 0 else 0.0
        count_share = by_vendor_cnt[top_vendor] / len(awards)

        if value_share >= dominance_threshold and by_vendor_cnt[top_vendor] >= min_awards:
            alerts.append(
                {
                    "official_id": off_id,
                    "top_vendor": top_vendor,
                    "vendor_award_count": by_vendor_cnt[top_vendor],
                    "total_awards_by_official": len(awards),
                    "vendor_value_share_pct": round(value_share * 100.0, 2),
                    "vendor_count_share_pct": round(count_share * 100.0, 2),
                    "top_vendor_total_value": round(top_val, 2),
                }
            )

    alerts.sort(key=lambda a: a["top_vendor_total_value"], reverse=True)
    return {
        "flagged": bool(alerts),
        "evaluated_officials": len(by_official),
        "alerts": alerts,
    }


def benchmark_lhkpn_by_peer_group(
    records: Iterable[WealthRecord],
    excess_cagr_margin: float = 0.20,
    min_peer_size: int = 3,
) -> dict:
    """Benchmark each official's LHKPN growth against the median of their own peer group."""
    recs = list(records)
    by_group: dict[str, list[tuple[WealthRecord, float | None, float]]] = defaultdict(list)

    for r in recs:
        cagr = compute_cagr(r.wealth_before, r.wealth_after, r.years_in_office)
        delta = r.wealth_after - r.wealth_before
        by_group[r.peer_group or "default"].append((r, cagr, delta))

    group_medians: dict[str, dict] = {}
    outliers: list[dict] = []

    for grp, items in by_group.items():
        if len(items) < min_peer_size:
            continue
        cagrs = [c for _, c, _ in items if c is not None]
        deltas = [d for _, _, d in items]
        med_cagr = median(cagrs) if cagrs else None
        med_delta = median(deltas)
        group_medians[grp] = {
            "count": len(items),
            "median_cagr_pct": round(med_cagr * 100.0, 2) if med_cagr is not None else None,
            "median_delta": round(med_delta, 2),
        }

        for r, cagr, delta in items:
            if cagr is not None and med_cagr is not None and (cagr - med_cagr) >= excess_cagr_margin:
                outliers.append(
                    {
                        "official_id": r.official_id,
                        "peer_group": grp,
                        "cagr_pct": round(cagr * 100.0, 2),
                        "peer_median_cagr_pct": round(med_cagr * 100.0, 2),
                        "excess_cagr_pct": round((cagr - med_cagr) * 100.0, 2),
                        "delta": round(delta, 2),
                        "peer_median_delta": round(med_delta, 2),
                    }
                )

    outliers.sort(key=lambda o: o["excess_cagr_pct"], reverse=True)
    return {
        "flagged": bool(outliers),
        "peer_groups": group_medians,
        "outliers": outliers,
        "verifiability": "self_reported",
    }

"""Module 6: Fiscal Cash-Flow & Procurement Econometrics.

Implements:
- Benford's Law First-Digit & Second-Digit tests (with micro-data sample-size guard)
- Last-Two-Digits rounding / psychological-pricing test
- Per-category Modified Z-Score (MAD) & IQR outlier detection
- Vendor concentration HHI (Herfindahl-Hirschman Index)
- Indonesia Perpres 16/2018 & 12/2021 Threshold Bunching / Contract Splitting (Rp200M / Rp100M)
- Open Contracting / ICW Opentender PFA indicators:
  Single Bidding, Participation Drop-off, Short Submission Window, Thin HPS Saving, Q4 Spike
"""

from __future__ import annotations

from collections import Counter, defaultdict
import math
from statistics import median
from typing import Iterable, Sequence

from .schemas import FiscalTransaction, ModuleScore, collect_sources

# Expected Benford's Law first-digit probabilities (1..9)
BENFORD_EXPECTED: dict[int, float] = {d: math.log10(1.0 + 1.0 / d) for d in range(1, 10)}

# Expected Benford's Law second-digit probabilities (0..9)
BENFORD_SECOND_EXPECTED: dict[int, float] = {
    d2: sum(math.log10(1.0 + 1.0 / (10 * d1 + d2)) for d1 in range(1, 10)) for d2 in range(10)
}

# Indonesia Perpres 16/2018 & 12/2021 legal thresholds for Pengadaan Langsung (IDR)
INDONESIA_LEGAL_THRESHOLDS: tuple[float, ...] = (100_000_000.0, 200_000_000.0)


def _leading_digit(value: float) -> int | None:
    v = abs(value)
    if v <= 0 or math.isnan(v) or math.isinf(v):
        return None
    while v < 1.0:
        v *= 10.0
    while v >= 10.0:
        v /= 10.0
    d = int(v)
    return d if 1 <= d <= 9 else None


def _second_digit(value: float) -> int | None:
    v = abs(value)
    if v < 10.0 or math.isnan(v) or math.isinf(v):
        return None
    s = f"{v:.10g}".replace(".", "").lstrip("0")
    if len(s) < 2 or not s[1].isdigit():
        return None
    return int(s[1])


def benford_first_digit_test(amounts: Iterable[float], min_sample: int = 50) -> dict:
    """Run Benford's Law first-digit conformity test (Chi-Square & Nigrini MAD).

    Per forensic accounting standards, Benford nonconformity is only scored as a
    statistical anomaly when `n >= min_sample` (default 50) on micro-level transactions.
    """
    digits = [d for a in amounts if (d := _leading_digit(a)) is not None]
    n = len(digits)
    if n == 0:
        return {"n": 0, "chi_square": 0.0, "mad": 0.0, "conformity": "insufficient_data", "observed": {}}

    counts = Counter(digits)
    chi_sq = 0.0
    abs_diffs: list[float] = []
    observed: dict[int, float] = {}

    for d in range(1, 10):
        obs_p = counts.get(d, 0) / n
        exp_p = BENFORD_EXPECTED[d]
        exp_c = exp_p * n
        observed[d] = round(obs_p, 4)
        chi_sq += ((counts.get(d, 0) - exp_c) ** 2) / exp_c
        abs_diffs.append(abs(obs_p - exp_p))

    mad = sum(abs_diffs) / 9.0
    if n < min_sample:
        conformity = "low_sample_size"
    elif mad <= 0.006:
        conformity = "close_conformity"
    elif mad <= 0.012:
        conformity = "acceptable_conformity"
    elif mad <= 0.015:
        conformity = "marginally_acceptable"
    else:
        conformity = "nonconformity"

    return {
        "n": n,
        "chi_square": round(chi_sq, 3),
        "mad": round(mad, 5),
        "conformity": conformity,
        "observed": observed,
    }


def benford_second_digit_test(amounts: Iterable[float], min_sample: int = 50) -> dict:
    """Run Benford's Law second-digit conformity test (Nigrini MAD thresholds)."""
    digits = [d for a in amounts if (d := _second_digit(a)) is not None]
    n = len(digits)
    if n == 0:
        return {"n": 0, "mad": 0.0, "conformity": "insufficient_data"}

    counts = Counter(digits)
    mad = sum(abs((counts.get(d, 0) / n) - BENFORD_SECOND_EXPECTED[d]) for d in range(10)) / 10.0
    if n < min_sample:
        conformity = "low_sample_size"
    elif mad <= 0.008:
        conformity = "close_conformity"
    elif mad <= 0.010:
        conformity = "acceptable_conformity"
    elif mad <= 0.012:
        conformity = "marginally_acceptable"
    else:
        conformity = "nonconformity"

    return {"n": n, "mad": round(mad, 5), "conformity": conformity}


def last_two_digits_rounding_test(amounts: Iterable[float]) -> dict:
    """Detect excessive round-number endings (last two integer digits == 00 or 50).

    For natural unrounded amounts, endings 00/50 occur ~2% of the time.
    Note: public budgets rounded to millions naturally end in 00, so we check the
    last two significant digits before trailing zeros as well as raw mod-100.
    """
    vals = [int(round(abs(a))) for a in amounts if a > 0 and not math.isnan(a)]
    n = len(vals)
    if n < 10:
        return {"n": n, "round_sig_ratio": 0.0, "flagged": False}

    sig_round = 0
    for v in vals:
        s = str(v).rstrip("0")
        # Numbers with only 1-2 significant digits (e.g. 500_000_000 -> "5", 150_000 -> "15")
        if len(s) <= 2:
            sig_round += 1
    ratio = sig_round / n
    return {"n": n, "round_sig_ratio": round(ratio, 4), "flagged": ratio >= 0.70}


def detect_threshold_bunching(
    transactions: Iterable[FiscalTransaction],
    thresholds: Sequence[float] = INDONESIA_LEGAL_THRESHOLDS,
    band_pct: float = 0.15,
) -> list[dict]:
    """Detect McCrary-style bunching just below legal direct-contracting thresholds.

    Compares count in `[T*(1-band_pct), T)` vs `[T, T*(1+band_pct)]`.
    Default thresholds: Rp 100M (consulting) & Rp 200M (goods/works) per Perpres 16/2018 & 12/2021.
    """
    txs = [t for t in transactions if t.amount > 0]
    findings: list[dict] = []

    for thr in thresholds:
        lower = thr * (1.0 - band_pct)
        upper = thr * (1.0 + band_pct)
        below = [t.tx_id for t in txs if lower <= t.amount < thr]
        above = [t.tx_id for t in txs if thr <= t.amount <= upper]
        if len(below) >= 3 and len(below) >= max(2 * len(above), len(above) + 2):
            ratio = len(below) / max(1, len(above))
            findings.append(
                {
                    "threshold": thr,
                    "below_count": len(below),
                    "above_count": len(above),
                    "bunching_ratio": round(ratio, 2),
                    "sample_tx_ids": below[:5],
                }
            )
    return findings


def detect_amount_outliers(transactions: Iterable[FiscalTransaction]) -> list[dict]:
    """Detect statistical outliers per category using Modified Z-Score (MAD) and IQR."""
    by_cat: dict[str, list[FiscalTransaction]] = defaultdict(list)
    for tx in transactions:
        if tx.amount > 0:
            by_cat[tx.category].append(tx)

    outliers: list[dict] = []
    for cat, txs in by_cat.items():
        if len(txs) < 4:
            continue
        vals = sorted(t.amount for t in txs)
        med = median(vals)
        abs_devs = [abs(v - med) for v in vals]
        mad = median(abs_devs)

        q1 = vals[len(vals) // 4]
        q3 = vals[(3 * len(vals)) // 4]
        iqr = q3 - q1
        upper_iqr = q3 + 1.5 * iqr

        for tx in txs:
            mod_z = 0.6745 * (tx.amount - med) / mad if mad > 0 else 0.0
            if mod_z > 3.5 or (iqr > 0 and tx.amount > upper_iqr):
                outliers.append(
                    {
                        "tx_id": tx.tx_id,
                        "category": cat,
                        "amount": tx.amount,
                        "median": round(med, 2),
                        "modified_z": round(mod_z, 2),
                    }
                )
    return outliers


def vendor_concentration_hhi(
    transactions: Iterable[FiscalTransaction],
    local_supplier_count: int | None = None,
) -> dict:
    """Compute Herfindahl-Hirschman Index (0..10,000) across procurement vendors.

    When `local_supplier_count` (N) is provided for thin/remote (3T) markets, computes
    the theoretical competitive floor `HHI_min = 10,000 / N` and normalized excess HHI
    so naturally small supplier pools do not trigger false-positive monopoly flags.
    """
    totals: dict[str, float] = defaultdict(float)
    for tx in transactions:
        if tx.vendor_id and tx.amount > 0:
            totals[tx.vendor_id] += tx.amount

    grand_total = sum(totals.values())
    if grand_total <= 0 or not totals:
        return {
            "vendor_count": 0,
            "hhi": 0.0,
            "normalized_hhi": 0.0,
            "level": "no_vendor_data",
            "top_vendor_share": 0.0,
        }

    shares = {v: (amt / grand_total) * 100.0 for v, amt in totals.items()}
    hhi = sum(s * s for s in shares.values())
    top_vendor, top_share = max(shares.items(), key=lambda kv: kv[1])

    effective_hhi = hhi
    thin_market_adjusted = False
    if local_supplier_count is not None and local_supplier_count >= 1:
        n_eff = max(local_supplier_count, len(totals))
        if n_eff == 1:
            effective_hhi = 0.0
            thin_market_adjusted = True
        else:
            hhi_min = 10000.0 / n_eff
            effective_hhi = max(0.0, (hhi - hhi_min) / (10000.0 - hhi_min)) * 10000.0
            if hhi >= 2500.0 and effective_hhi < 2500.0:
                thin_market_adjusted = True

    if effective_hhi >= 2500.0:
        level = "highly_concentrated"
    elif effective_hhi >= 1500.0:
        level = "moderately_concentrated"
    else:
        level = "competitive"

    return {
        "vendor_count": len(totals),
        "hhi": round(hhi, 2),
        "normalized_hhi": round(effective_hhi, 2),
        "thin_market_adjusted": thin_market_adjusted,
        "level": level,
        "top_vendor": top_vendor,
        "top_vendor_share": round(top_share, 2),
    }


def year_end_spending_spike(transactions: Iterable[FiscalTransaction]) -> dict:
    """Measure Q4 (Oct-Dec) and December share of total annual spending."""
    total = 0.0
    q4 = 0.0
    dec = 0.0
    months_seen: set[int] = set()

    for tx in transactions:
        if tx.amount <= 0 or not (1 <= tx.month <= 12):
            continue
        total += tx.amount
        months_seen.add(tx.month)
        if tx.month >= 10:
            q4 += tx.amount
        if tx.month == 12:
            dec += tx.amount

    if total <= 0:
        return {"q4_share": 0.0, "dec_share": 0.0, "months_covered": 0}

    return {
        "q4_share": round(q4 / total, 4),
        "dec_share": round(dec / total, 4),
        "months_covered": len(months_seen),
    }


def evaluate_fiscal_audit(
    transactions: Iterable[FiscalTransaction],
    data_granularity: str = "transaction",  # transaction | aggregate
    legal_thresholds: Sequence[float] = INDONESIA_LEGAL_THRESHOLDS,
    short_window_days: int = 5,
    market_context: str = "open_market",  # open_market | remote_region | specialized_monopoly
    local_supplier_count: int | None = None,
) -> ModuleScore:
    """Run full fiscal cash-flow & procurement econometric audit.

    Set `data_granularity="aggregate"` for macro budget tables (e.g. DJPK APBD) to prevent
    Benford's Law false positives on aggregated line items.
    """
    txs = [t for t in transactions if t.amount > 0]
    if not txs:
        return ModuleScore(
            module="fiscal",
            score=50.0,
            completeness=0.0,
            flags=("no_fiscal_transactions",),
            details={},
            sources=(),
        )

    benford = benford_first_digit_test(t.amount for t in txs)
    benford_d2 = benford_second_digit_test(t.amount for t in txs)
    rounding = last_two_digits_rounding_test(t.amount for t in txs)
    outliers = detect_amount_outliers(txs)
    hhi = vendor_concentration_hhi(txs, local_supplier_count=local_supplier_count)
    spike = year_end_spending_spike(txs)
    bunching = (
        detect_threshold_bunching(txs, thresholds=legal_thresholds)
        if data_granularity == "transaction"
        else []
    )

    # HPS proximity & thin saving (< 2% saving vs HPS)
    hps_txs = [t for t in txs if t.hps_estimate and t.hps_estimate > 0]
    near_hps = [t.tx_id for t in hps_txs if 0.98 <= (t.amount / t.hps_estimate) <= 1.02]
    near_hps_ratio = len(near_hps) / len(hps_txs) if hps_txs else 0.0

    # Fazekas / OCP / ICW PFA procurement competition metrics
    bid_txs = [t for t in txs if t.bidder_count is not None]
    single_bids = [t.tx_id for t in bid_txs if t.bidder_count == 1]
    single_bid_rate = len(single_bids) / len(bid_txs) if bid_txs else 0.0

    # Participation drop-off (many registered, very few actually bid -> "bluffing" / barrier)
    dropoff_txs = [
        t for t in txs if t.registered_bidders and t.bidder_count is not None and t.registered_bidders >= 5
    ]
    severe_dropoff = [
        t.tx_id for t in dropoff_txs if (t.bidder_count / t.registered_bidders) <= 0.20
    ]

    window_txs = [t for t in txs if t.submission_days is not None]
    short_windows = [t.tx_id for t in window_txs if t.submission_days < short_window_days]
    short_window_rate = len(short_windows) / len(window_txs) if window_txs else 0.0

    # Completeness
    comp_parts = [
        1.0 if len(txs) >= 20 else len(txs) / 20.0,
        1.0 if hhi["vendor_count"] > 0 else 0.0,
        1.0 if spike["months_covered"] >= 6 else spike["months_covered"] / 6.0,
        1.0 if hps_txs else 0.0,
        1.0 if (bid_txs or window_txs) else 0.0,
        sum(1 for t in txs if t.source_url) / len(txs),
    ]
    completeness = sum(comp_parts) / len(comp_parts)

    penalty = 0.0
    flags: list[str] = []

    if market_context != "open_market":
        flags.append(f"market_context_note:{market_context}")
    context_damp = 0.65 if market_context in {"remote_region", "specialized_monopoly"} else 1.0

    # Only penalize Benford on micro-level transactions with sufficient sample size
    if data_granularity == "transaction":
        if benford["conformity"] == "nonconformity":
            penalty += 20.0
            flags.append(f"benford_d1_nonconformity(mad={benford['mad']:.4f})")
        elif benford["conformity"] == "marginally_acceptable":
            penalty += 8.0
            flags.append(f"benford_d1_marginal(mad={benford['mad']:.4f})")

        if benford_d2["conformity"] == "nonconformity":
            penalty += 10.0
            flags.append(f"benford_d2_nonconformity(mad={benford_d2['mad']:.4f})")

        if rounding["flagged"]:
            penalty += 8.0
            flags.append(f"excessive_round_amounts({rounding['round_sig_ratio']*100:.0f}%)")
    else:
        flags.append("benford_skipped_aggregate_data")

    outlier_rate = len(outliers) / len(txs)
    if outlier_rate > 0.10:
        penalty += min(20.0, outlier_rate * 100.0)
        flags.append(f"elevated_amount_outliers({len(outliers)}/{len(txs)})")

    if hhi.get("thin_market_adjusted"):
        flags.append(f"thin_market_hhi_adjusted(raw={hhi['hhi']:.0f},norm={hhi['normalized_hhi']:.0f})")
    if hhi["level"] == "highly_concentrated":
        penalty += 22.0 * context_damp
        flags.append(f"high_vendor_concentration(hhi={hhi['normalized_hhi']:.0f})")
    elif hhi["level"] == "moderately_concentrated":
        penalty += 10.0 * context_damp
        flags.append(f"moderate_vendor_concentration(hhi={hhi['normalized_hhi']:.0f})")

    if spike["months_covered"] >= 6 and (spike["q4_share"] > 0.45 or spike["dec_share"] > 0.25):
        penalty += 15.0
        flags.append(
            f"year_end_spending_spike(q4={spike['q4_share']*100:.1f}%,dec={spike['dec_share']*100:.1f}%)"
        )

    if len(hps_txs) >= 3 and near_hps_ratio >= 0.60:
        penalty += 15.0
        flags.append(f"repeated_thin_hps_saving({len(near_hps)}/{len(hps_txs)})")

    if bunching:
        penalty += min(25.0, 15.0 * len(bunching))
        for b in bunching:
            flags.append(
                f"threshold_bunching_below_{int(b['threshold'])}({b['below_count']}_vs_{b['above_count']})"
            )

    if len(bid_txs) >= 3 and single_bid_rate >= 0.40:
        penalty += min(25.0, single_bid_rate * 35.0) * context_damp
        flags.append(f"high_single_bidding({len(single_bids)}/{len(bid_txs)})")

    if len(dropoff_txs) >= 2 and len(severe_dropoff) / len(dropoff_txs) >= 0.50:
        penalty += 10.0
        flags.append(f"bidder_participation_dropoff({len(severe_dropoff)}/{len(dropoff_txs)})")

    if len(window_txs) >= 3 and short_window_rate >= 0.30:
        penalty += min(18.0, short_window_rate * 30.0)
        flags.append(f"short_submission_window({len(short_windows)}/{len(window_txs)})")

    score = max(0.0, min(100.0, 100.0 - penalty))
    return ModuleScore(
        module="fiscal",
        score=round(score, 2),
        completeness=round(completeness, 3),
        flags=tuple(flags),
        details={
            "transaction_count": len(txs),
            "data_granularity": data_granularity,
            "market_context": market_context,
            "total_amount": round(sum(t.amount for t in txs), 2),
            "benford": benford,
            "benford_d2": benford_d2,
            "rounding": rounding,
            "outliers": outliers,
            "threshold_bunching": bunching,
            "vendor_hhi": hhi,
            "year_end_spike": spike,
            "near_hps_count": len(near_hps),
            "single_bid_rate": round(single_bid_rate, 3),
            "short_window_rate": round(short_window_rate, 3),
        },
        sources=collect_sources(txs),
    )

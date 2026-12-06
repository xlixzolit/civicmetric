"""Shared data schemas, Indonesian numeric parsers, and provenance utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Iterable, Optional


def parse_currency(value: str | int | float | None) -> Optional[float]:
    """Parse IDR/international numeric strings (e.g. 'Rp 1.250.000,50', '1,250,000.50')."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text.lower() in {"na", "n/a", "null", "none", "-"}:
        return None
    cleaned_prefix = re.sub(r"(?i)\b(rp|idr|usd)\b", "", text).strip()
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", cleaned_prefix):
        try:
            return float(cleaned_prefix)
        except ValueError:
            return None

    cleaned = re.sub(r"[^\d,.\-]", "", cleaned_prefix)
    if not cleaned:
        return None

    # Handle Indonesian format (dots as thousand separators, comma as decimal)
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "." in cleaned:
        parts = cleaned.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            cleaned = cleaned.replace(".", "")

    try:
        return float(cleaned)
    except ValueError:
        return None


@dataclass(frozen=True)
class EducationRecord:
    """Time-aligned academic credential with program quality at enrollment year."""

    institution_name: str
    program_name: str
    level: str = "bachelor"  # high_school | diploma | bachelor | master | doctorate
    enrollment_year: Optional[int] = None
    accreditation_tier: Optional[str] = None  # A/unggul | B/baik_sekali | C/baik | unaccredited
    program_rank_percentile: Optional[float] = None  # 0.0 (lowest) to 100.0 (top) at enrollment_year
    ranking_source_url: str = ""


@dataclass(frozen=True)
class OfficialProfile:
    """Public official profile for technocracy and integrity analysis."""

    official_id: str
    name: str
    institution: str
    role: str
    institution_domains: tuple[str, ...]
    education_fields: tuple[str, ...] = ()
    education_level: str = "bachelor"  # diploma | bachelor | master | doctorate
    relevant_years: float = 0.0
    total_career_years: float = 0.0
    education_records: tuple[EducationRecord, ...] = ()
    source_url: str = ""
    verifiability: str = "institutional_roster"  # verified_registry | institutional_roster | self_reported | unspecified


@dataclass(frozen=True)
class PolicyProgram:
    """Public policy or program with target vs actual outcome metrics."""

    program_id: str
    name: str
    institution: str
    budget_allocated: float
    budget_realized: float
    target_metric: float
    actual_metric: float
    baseline_metric: Optional[float] = None
    higher_is_better: bool = True
    metric_type: str = "independent_outcome"  # independent_outcome | administrative_output
    control_baseline_metric: Optional[float] = None
    control_actual_metric: Optional[float] = None
    source_url: str = ""


@dataclass(frozen=True)
class RelationEdge:
    """Evidence-linked relationship between public actors, institutions, or vendors."""

    source_id: str
    target_id: str
    relation_type: str  # FAMILY | POLITICAL | ALUMNI | FORMER_COLLEAGUE | DELIBERATION | VENDOR_LINK
    weight: float = 1.0
    source_url: str = ""


@dataclass(frozen=True)
class BackgroundSignal:
    """Verified public background record (legal, audit, ethics, or commendation)."""

    official_id: str
    category: str  # legal_conviction | audit_finding | ethics_sanction | procurement_blacklist | transparency_award
    severity: float  # 0.0 to 1.0 (negative risk); negative value allowed for positive commendations
    description: str
    year: int
    source_url: str = ""
    verifiability: str = "verified_registry"  # verified_judicial | verified_registry | institutional_roster | self_reported | unspecified


@dataclass(frozen=True)
class WealthSnapshot:
    """Single-year wealth disclosure point (e.g. annual LHKPN report)."""

    year: int
    total_wealth: float
    cash_equivalents: Optional[float] = None
    property_assets: Optional[float] = None
    securities_value: Optional[float] = None
    debt: Optional[float] = None


@dataclass(frozen=True)
class WealthRecord:
    """Public wealth disclosure record (e.g. LHKPN) before and after tenure."""

    official_id: str
    wealth_before: float
    wealth_after: float
    years_in_office: float
    estimated_official_income_total: float
    peer_group: str = "default"
    cash_before: Optional[float] = None
    cash_after: Optional[float] = None
    debt_before: Optional[float] = None
    debt_after: Optional[float] = None
    securities_value: Optional[float] = None
    snapshots: tuple[WealthSnapshot, ...] = ()
    source_url: str = ""
    verifiability: str = "self_reported"  # self_reported (e.g. LHKPN) | verified_registry | unspecified


@dataclass(frozen=True)
class FiscalTransaction:
    """Public budget line item, regional cash flow, or procurement contract."""

    tx_id: str
    institution: str
    region: str
    category: str
    amount: float
    month: int  # 1..12
    vendor_id: Optional[str] = None
    hps_estimate: Optional[float] = None
    bidder_count: Optional[int] = None
    registered_bidders: Optional[int] = None
    submission_days: Optional[int] = None
    procurement_method: Optional[str] = None  # tender | pengadaan_langsung | e_katalog
    co_bidders: tuple[str, ...] = ()  # participating vendor IDs in the tender (for bid-rotation analysis)
    unit_price: Optional[float] = None  # contract unit price (for price-reference benchmarking)
    source_url: str = ""
    verifiability: str = "verified_fiscal"  # verified_fiscal | verified_registry | self_reported | unspecified


@dataclass(frozen=True)
class ModuleScore:
    """Standardized output for every civicmetric module."""

    module: str
    score: float  # Normalized 0.0 (worst / highest risk) to 100.0 (best / healthiest)
    completeness: float  # 0.0 to 1.0 data completeness / confidence
    flags: tuple[str, ...] = ()
    details: dict = field(default_factory=dict)
    sources: tuple[str, ...] = ()


def collect_sources(items: Iterable[object]) -> tuple[str, ...]:
    """Extract unique non-empty source_url strings preserving order."""
    seen: list[str] = []
    for item in items:
        url = getattr(item, "source_url", "")
        if url and url not in seen:
            seen.append(url)
    return tuple(seen)


def summarize_verifiability(items: Iterable[object]) -> dict[str, int]:
    """Count evidence records by verifiability tier (e.g. verified_fiscal vs self_reported)."""
    counts: dict[str, int] = {}
    for item in items:
        tier = str(getattr(item, "verifiability", "unspecified") or "unspecified")
        counts[tier] = counts.get(tier, 0) + 1
    return counts

"""Entity Resolution: canonical normalization & fuzzy clustering for Indonesian officials and vendors.

Zero-dependency module designed to unify variant spellings of companies
(e.g. 'PT. Mitra Utama (Persero) Tbk.' vs 'MITRA UTAMA') and public officials
(e.g. 'Prof. Dr. H. Budi Santoso, S.H., M.H.' vs 'Budi Santoso') so hidden
monopolies and conflict-of-interest links are not fragmented across records.
"""

from __future__ import annotations

from dataclasses import replace
from difflib import SequenceMatcher
import re
from typing import Iterable

from .schemas import FiscalTransaction

_COMPANY_STOPWORDS = {
    "pt",
    "cv",
    "ud",
    "fa",
    "pd",
    "perum",
    "perumda",
    "firma",
    "koperasi",
    "persero",
    "tbk",
    "inc",
    "ltd",
    "llc",
    "corp",
    "co",
}

_PERSON_PREFIXES = {
    "prof",
    "dr",
    "ir",
    "drs",
    "dra",
    "h",
    "hj",
    "kh",
    "tgh",
    "r",
    "rm",
    "raden",
    "andi",
    "brigjen",
    "irjen",
    "komjen",
    "mayjen",
    "letjen",
    "jend",
    "purn",
}

_PERSON_SUFFIX_RE = re.compile(
    r"(?:,|\s)+\b(?:"
    r"s\.?\s*(?:h|e|t|os|ip|i\.?p|kom|pd|ked|psi|ag|si|pt|farm|gz|tr|hum|sn|ik)"
    r"|m\.?\s*(?:h|m|t|si|a\.?p|a|sc|ba|pd|kes|kn|kom|hum|eng|phi|fin|ip)"
    r"|ph\.?\s*d|ll\.?\s*m|ll\.?\s*b|dr|sp\.?\s*[a-z]{1,4}|ak|ca|cpa|sh|se|mh|mm|msi|map|sip|st"
    r")\b\.?",
    re.IGNORECASE,
)


def normalize_company_name(name: str) -> str:
    """Normalize an Indonesian or international company name to a canonical token string."""
    text = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    tokens = [tok for tok in text.split() if tok and tok not in _COMPANY_STOPWORDS]
    return " ".join(tokens)


def normalize_person_name(name: str) -> str:
    """Strip common Indonesian academic/honorific prefixes and degree suffixes from a person name."""
    cleaned = _PERSON_SUFFIX_RE.sub(" ", name)
    cleaned = re.sub(r"[^a-z\s]", " ", cleaned.lower())
    tokens = cleaned.split()
    while tokens and tokens[0] in _PERSON_PREFIXES:
        tokens.pop(0)
    return " ".join(tokens)


def entity_similarity(a: str, b: str, entity_type: str = "company") -> float:
    """Compute similarity in [0.0, 1.0] combining canonical token Jaccard and sequence ratio."""
    norm_fn = normalize_person_name if entity_type == "person" else normalize_company_name
    na, nb = norm_fn(a), norm_fn(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0

    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    seq = SequenceMatcher(None, na, nb).ratio()
    return round(0.55 * seq + 0.45 * jaccard, 4)


def resolve_entities(
    names: Iterable[str],
    entity_type: str = "company",
    threshold: float = 0.84,
) -> dict:
    """Cluster variant entity names into canonical representatives.

    Returns:
        {
            "mapping": {original_name: canonical_name, ...},
            "clusters": [[variant1, variant2, ...], ...],
        }
    """
    unique_names = list(dict.fromkeys(n.strip() for n in names if n and n.strip()))
    clusters: list[list[str]] = []

    for name in unique_names:
        placed = False
        for cluster in clusters:
            if entity_similarity(name, cluster[0], entity_type=entity_type) >= threshold:
                cluster.append(name)
                placed = True
                break
        if not placed:
            clusters.append([name])

    mapping: dict[str, str] = {}
    for cluster in clusters:
        # Canonical label = shortest clean representative in the cluster
        canonical = min(cluster, key=lambda s: (len(s), s.lower()))
        for member in cluster:
            mapping[member] = canonical

    return {"mapping": mapping, "clusters": clusters}


def canonicalize_transactions_vendors(
    transactions: Iterable[FiscalTransaction],
    threshold: float = 0.84,
) -> tuple[list[FiscalTransaction], dict[str, str]]:
    """Unify variant vendor names across transactions before HHI and bipartite graph audits."""
    tx_list = list(transactions)
    vendor_names = [t.vendor_id for t in tx_list if t.vendor_id]
    resolved = resolve_entities(vendor_names, entity_type="company", threshold=threshold)
    mapping = resolved["mapping"]

    unified = [
        replace(t, vendor_id=mapping.get(t.vendor_id, t.vendor_id)) if t.vendor_id else t
        for t in tx_list
    ]
    return unified, mapping

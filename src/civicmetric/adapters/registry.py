"""UU KIP-compliant public official & registry adapters (zero external dependencies).

Structured parsers for Indonesian public registries:
1. e-Announcement LHKPN KPK (elhkpn.kpk.go.id) -> WealthRecord (verifiability='self_reported')
2. Daftar Hitam LKPP (inaproc.id)              -> BackgroundSignal (verifiability='verified_registry')
3. Direktori Putusan MA (putusan3.mahkamahagung.go.id) -> BackgroundSignal (verifiability='verified_judicial')
4. Official Leadership Rosters (*.go.id)       -> OfficialProfile (verifiability='institutional_roster')

Every parsed record preserves its `source_url` and `verifiability` tier so audits remain
transparent about self-reported vs. independently verified public evidence.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ..entity import normalize_company_name, normalize_person_name
from ..schemas import (
    BackgroundSignal,
    OfficialProfile,
    WealthRecord,
    WealthSnapshot,
    parse_currency,
)

DEFAULT_LHKPN_URL = "https://elhkpn.kpk.go.id/"
DEFAULT_LKPP_BLACKLIST_URL = "https://inaproc.id/daftar-hitam"
DEFAULT_MA_VERDICT_URL = "https://putusan3.mahkamahagung.go.id/"


def _read_rows(path: Path | str) -> list[dict[str, Any]]:
    p = Path(path)
    if p.suffix.lower() == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return [r for r in raw if isinstance(r, dict)]
        if isinstance(raw, dict):
            for key in ("data", "rows", "items", "records", "results"):
                val = raw.get(key)
                if isinstance(val, list):
                    return [r for r in val if isinstance(r, dict)]
        return []
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _pick(row: dict[str, Any], *keys: str) -> str:
    lowered = {str(k).strip().lower(): v for k, v in row.items()}
    for k in keys:
        val = lowered.get(k.lower())
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return ""


def _parse_int(val: str, default: int) -> int:
    if not val:
        return default
    try:
        return int(float(val))
    except ValueError:
        return default


def _parse_float(val: str, default: float = 0.0) -> float:
    if not val:
        return default
    try:
        return float(val)
    except ValueError:
        return default


def _split_list(val: Any) -> tuple[str, ...]:
    if isinstance(val, (list, tuple)):
        return tuple(str(x).strip() for x in val if str(x).strip())
    text = str(val or "").strip()
    if not text:
        return ()
    sep = ";" if ";" in text else ","
    return tuple(part.strip() for part in text.split(sep) if part.strip())


def load_lhkpn_records(
    path: Path | str,
    default_annual_official_income: float = 360_000_000.0,
    default_source_url: str = DEFAULT_LHKPN_URL,
) -> list[WealthRecord]:
    """Parse e-Announcement LHKPN CSV/JSON rows into multi-year WealthRecord objects.

    Multiple annual rows for the same official are grouped chronologically into
    `snapshots`, with `wealth_before` (earliest year) and `wealth_after` (latest year).
    All LHKPN records are explicitly tagged `verifiability='self_reported'`.
    """
    rows = _read_rows(path)
    grouped: dict[str, list[dict[str, Any]]] = {}

    for row in rows:
        official_id = _pick(row, "official_id", "nhk", "nik_publik", "id_pejabat")
        name = _pick(row, "nama", "nama_lengkap", "name", "official_name")
        key = official_id or normalize_person_name(name)
        if not key:
            continue
        grouped.setdefault(key, []).append(row)

    records: list[WealthRecord] = []
    for key, items in grouped.items():
        parsed_snaps: list[tuple[int, WealthSnapshot, dict[str, Any]]] = []
        for row in items:
            year = _parse_int(_pick(row, "tahun", "tahun_lapor", "year", "tanggal_lapor")[:4], 2024)
            total = parse_currency(
                _pick(row, "total_harta", "total_harta_kekayaan", "total_wealth", "harta_bersih")
            )
            if total is None:
                continue
            cash = parse_currency(_pick(row, "kas", "kas_setara_kas", "cash_equivalents", "cash"))
            prop = parse_currency(_pick(row, "tanah_bangunan", "properti", "property_assets"))
            sec = parse_currency(_pick(row, "surat_berharga", "securities", "securities_value"))
            debt = parse_currency(_pick(row, "hutang", "utang", "debt"))
            snap = WealthSnapshot(
                year=year,
                total_wealth=total,
                cash_equivalents=cash,
                property_assets=prop,
                securities_value=sec,
                debt=debt,
            )
            parsed_snaps.append((year, snap, row))

        if not parsed_snaps:
            continue
        parsed_snaps.sort(key=lambda x: x[0])
        first_year, first_snap, first_row = parsed_snaps[0]
        last_year, last_snap, last_row = parsed_snaps[-1]

        years_span = max(1.0, float(last_year - first_year))
        explicit_income = parse_currency(
            _pick(last_row, "estimated_official_income_total", "estimasi_penghasilan_total")
        )
        annual_income = parse_currency(_pick(last_row, "penghasilan_tahunan", "annual_income"))
        if explicit_income is not None and explicit_income > 0:
            est_income = explicit_income
        elif annual_income is not None and annual_income > 0:
            est_income = annual_income * years_span
        else:
            est_income = default_annual_official_income * years_span

        peer_group = _pick(last_row, "peer_group", "jabatan", "instansi", "lembaga") or "default"
        source_url = _pick(last_row, "source_url", "url", "tautan") or _pick(
            first_row, "source_url", "url", "tautan"
        ) or default_source_url

        records.append(
            WealthRecord(
                official_id=key,
                wealth_before=first_snap.total_wealth,
                wealth_after=last_snap.total_wealth,
                years_in_office=years_span,
                estimated_official_income_total=est_income,
                peer_group=peer_group,
                cash_before=first_snap.cash_equivalents,
                cash_after=last_snap.cash_equivalents,
                debt_before=first_snap.debt,
                debt_after=last_snap.debt,
                securities_value=last_snap.securities_value,
                snapshots=tuple(s for _, s, _ in parsed_snaps),
                source_url=source_url,
                verifiability="self_reported",
            )
        )

    return records


def load_lkpp_blacklist(
    path: Path | str,
    default_source_url: str = DEFAULT_LKPP_BLACKLIST_URL,
) -> list[BackgroundSignal]:
    """Parse LKPP Vendor Blacklist (Daftar Hitam) CSV/JSON into BackgroundSignal records."""
    rows = _read_rows(path)
    signals: list[BackgroundSignal] = []

    for row in rows:
        vendor_name = _pick(row, "nama_penyedia", "nama_vendor", "vendor_name", "company", "penyedia")
        vendor_id = _pick(row, "vendor_id", "npwp", "id_penyedia") or normalize_company_name(vendor_name)
        if not vendor_id:
            continue

        reason = _pick(row, "alasan", "pelanggaran", "keterangan", "reason", "description") or (
            "LKPP procurement blacklist sanction"
        )
        sk_number = _pick(row, "nomor_sk", "sk_number", "no_sk")
        desc = f"{vendor_name or vendor_id}: {reason}" + (f" (SK {sk_number})" if sk_number else "")
        year_raw = _pick(row, "tahun", "year", "tanggal_tayang", "tanggal_mulai")
        year = _parse_int(year_raw[:4], 2024)
        source_url = _pick(row, "source_url", "url", "tautan") or default_source_url

        signals.append(
            BackgroundSignal(
                official_id=vendor_id,
                category="procurement_blacklist",
                severity=0.85,
                description=desc,
                year=year,
                source_url=source_url,
                verifiability="verified_registry",
            )
        )

    return signals


def load_ma_verdicts(
    path: Path | str,
    default_source_url: str = DEFAULT_MA_VERDICT_URL,
) -> list[BackgroundSignal]:
    """Parse Supreme Court (Direktori Putusan MA) CSV/JSON records into BackgroundSignal records."""
    rows = _read_rows(path)
    signals: list[BackgroundSignal] = []

    for row in rows:
        subject_id = _pick(row, "official_id", "subject_id", "terdakwa_id")
        subject_name = _pick(row, "terdakwa", "nama_terdakwa", "nama", "defendant", "name")
        actor_id = subject_id or normalize_person_name(subject_name)
        if not actor_id:
            continue

        case_no = _pick(row, "nomor_putusan", "no_putusan", "case_number", "nomor_perkara")
        classification = _pick(row, "klasifikasi", "perkara", "jenis_perkara", "category", "offense")
        verdict = _pick(row, "amar", "amar_putusan", "putusan", "verdict", "status")

        low_text = f"{classification} {verdict}".lower()
        # Skip acquittals (bebas / lepas) so they are not flagged as convictions
        if any(term in low_text for term in ("bebas", "lepas dari segala tuntutan", "acquitted")):
            continue

        if any(term in low_text for term in ("korupsi", "tipikor", "suap", "gratifikasi", "pencucian uang", "tppu")):
            severity = 1.0
        elif any(term in low_text for term in ("pidana", "penjara", "guilty", "terbukti")):
            severity = 0.85
        else:
            severity = 0.70

        year_raw = _pick(row, "tahun", "tahun_putusan", "tanggal_putusan", "year")
        year = _parse_int(year_raw[:4], 2024)
        desc_parts = [p for p in (case_no, classification, verdict) if p]
        description = " — ".join(desc_parts) if desc_parts else "Final court conviction record"
        source_url = _pick(row, "source_url", "url", "link_putusan") or default_source_url

        signals.append(
            BackgroundSignal(
                official_id=actor_id,
                category="legal_conviction",
                severity=severity,
                description=description,
                year=year,
                source_url=source_url,
                verifiability="verified_judicial",
            )
        )

    return signals


def load_official_roster(
    path: Path | str,
    default_institution: str = "Public Agency",
    default_source_url: str = "",
) -> list[OfficialProfile]:
    """Parse official *.go.id leadership roster CSV/JSON into OfficialProfile records."""
    rows = _read_rows(path)
    profiles: list[OfficialProfile] = []

    for idx, row in enumerate(rows, start=1):
        name = _pick(row, "nama", "nama_lengkap", "name", "official_name")
        if not name:
            continue
        official_id = _pick(row, "official_id", "nip", "id") or f"OFF-{idx:03d}:{normalize_person_name(name)}"
        institution = _pick(row, "instansi", "kementerian", "lembaga", "institution") or default_institution
        role = _pick(row, "jabatan", "role", "posisi", "position") or "Official"
        domains = _split_list(
            row.get("institution_domains") or _pick(row, "bidang_instansi", "sektor", "domains")
        )
        edu_fields = _split_list(
            row.get("education_fields") or _pick(row, "bidang_pendidikan", "jurusan", "education")
        )
        edu_level = (_pick(row, "education_level", "jenjang", "pendidikan_terakhir") or "bachelor").lower()
        level_map = {
            "s3": "doctorate",
            "doktor": "doctorate",
            "phd": "doctorate",
            "s2": "master",
            "magister": "master",
            "s1": "bachelor",
            "sarjana": "bachelor",
            "d3": "diploma",
            "d4": "bachelor",
        }
        edu_level = level_map.get(edu_level, edu_level)

        relevant_years = _parse_float(_pick(row, "relevant_years", "tahun_relevan"), 0.0)
        total_years = _parse_float(_pick(row, "total_career_years", "tahun_karier", "masa_kerja"), relevant_years)
        source_url = _pick(row, "source_url", "url", "profil_url") or default_source_url

        profiles.append(
            OfficialProfile(
                official_id=official_id,
                name=name,
                institution=institution,
                role=role,
                institution_domains=domains,
                education_fields=edu_fields,
                education_level=edu_level,
                relevant_years=relevant_years,
                total_career_years=max(total_years, relevant_years),
                source_url=source_url,
                verifiability="institutional_roster",
            )
        )

    return profiles

# Legal Notice, Scope & Responsible Use

> **Not Legal Advice:** This document outlines the intended scope, ethical boundaries, and statutory compliance principles of `civicmetric` for open-source contributors and users. It is provided for informational purposes only and does not constitute formal legal counsel.

## 1. Nature of the Software (Tool Only — Not a Verdict or Publication)

`civicmetric` is a **general-purpose, offline, open-source statistical and econometric software library** licensed under the [MIT License](LICENSE) (`"AS IS"`, without warranty of any kind).

- **Screening, Not Legal Proof:** Outputs (scores, flags, risk tiers, and confidence metrics) are mathematical anomaly indicators derived strictly from user-supplied datasets. They **do not** constitute legal proof of corruption, fraud, collusion, or wrongdoing, nor does the absence of flags guarantee integrity.
- **No Hosted Database or Public Profiles:** This project does not operate a centralized database of individuals, officials, or private vendors, and does not publish accusations against any named person or entity.
- **User Responsibility:** Users are solely responsible for the lawful acquisition, accuracy, verification, and publication of any datasets they process using `civicmetric`.

## 2. Statutory Compliance Principles (Indonesian & General Context)

When `civicmetric` is used on Indonesian public-sector data, users and contributors must operate strictly within applicable laws:

1. **Open Public Information (`UU No. 14 Tahun 2008` — UU KIP):**
   - Process only lawfully published public information (e.g., APBN/APBD budgets, LPSE/SIRUP procurement records, BPS statistics, official court verdicts, LKPP vendor blacklists, and public e-Announcement LHKPN summaries).
   - **Never** process classified or exempted information under **Pasal 17 UU KIP** (state defense/intelligence secrets, banking secrecy, ongoing confidential investigations, or private personal data).
2. **Public Participation in Anti-Corruption (`Pasal 41 UU Tipikor` jo. `PP No. 43 Tahun 2018`):**
   - Analytical outputs are intended to support lawful civic oversight, academic research, and journalistic verification in the public interest.
3. **Personal Data Protection (`UU No. 27 Tahun 2022` — UU PDP):**
   - **Prohibited:** Collecting, storing, or redistributing non-public personal data (e.g., NIK, home addresses, personal phone numbers, bank accounts, or private family records) without a valid legal basis.
   - Always prefer aggregated institutional datasets and keep local individual screening strictly offline.
4. **No Illegal Access or Aggressive Scraping (`Pasal 30 & 32 UU ITE`):**
   - `civicmetric` is intentionally designed as an **offline parser** with zero built-in web scrapers.
   - **Prohibited:** Bypassing authentication/CAPTCHAs, exploiting vulnerabilities, or running high-frequency scraping that disrupts government servers.
5. **Defamation, Civil Liability & Good-Faith Reporting (`UU No. 1 Tahun 2024` / UU ITE, `Putusan MK No. 105/PUU-XXII/2024`, `UU No. 1 Tahun 2023` / KUHP Baru, & `Pasal 1365 & 1372 KUHPerdata`):**
   - While constitutional jurisprudence distinguishes institutional public-interest critique from personal defamation, **individuals and private corporations/vendors retain both criminal and civil remedies** against false or unverified accusations.
   - Users must never publish unverified allegations labeling any named individual or company as corrupt or guilty based solely on statistical flags. Always verify primary documents, cite official `source_url` provenance, and disclose data completeness/limitations transparently (also respecting **Pasal 263–264 KUHP Baru** & **Pasal 28 ayat (3) UU ITE**).
6. **Copyright (`Pasal 42 & 43 UU No. 28 Tahun 2014` — UU Hak Cipta):**
   - Official laws, government budget tables, and court decisions are public-domain materials; do not copy copyrighted news articles, media photographs, or proprietary commercial databases into `civicmetric` repositories or derivatives.

## 3. Guidelines for Contributors

- Keep all repository fixtures and tests **synthetic** (fictional names/IDs) or strictly aggregated public macro statistics (`*.go.id`).
- Preserve `source_url` and `verifiability` tier metadata across all adapters so self-reported disclosures (e.g., LHKPN) are never conflated with independently verified judicial or fiscal records.

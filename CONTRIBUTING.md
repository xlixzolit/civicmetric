# Contributing to civicmetric

Thank you for your interest in contributing to `civicmetric`!

## Principles
1. **Transparency first:** Every statistical or graph formula must be deterministic, readable, and documented.
2. **Evidence-linked data:** Never commit unverified personal accusations or private personal data. Demo datasets must use public official sources or clearly labeled synthetic fixtures.
3. **Minimal dependencies:** Keep core mathematical modules dependency-free Python (standard library only).

## Local Development

```bash
git clone https://github.com/xlixzolit/civicmetric.git
cd civicmetric
pip install -e ".[dev]"
python3 -m unittest discover -s tests -v
```

## Pull Request Checklist
- Add or update unit tests covering new formulas or edge cases.
- Ensure all tests and CLI smoke checks pass.
- Keep functions focused, typed, and well-documented.

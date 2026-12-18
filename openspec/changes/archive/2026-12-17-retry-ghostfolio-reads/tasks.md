## 1. Ghostfolio transport recovery

- [x] 1.1 Cover the transient read, token exchange and retry limit scenarios in `tests/test_ghostfolio_auth.py`. Run `.venv/bin/python -m pytest -q tests/test_ghostfolio_auth.py`.
- [x] 1.2 Preserve the single financial write attempt in `ghostfolio_degiro_sync/ghostfolio.py`. Run the same offline tests, then run the full suite and the core integrity check.

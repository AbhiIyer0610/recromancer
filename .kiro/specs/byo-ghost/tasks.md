# Tasks: byo-ghost

Each task ends with its own checks passing. Commands run from `backend` with the venv tools
(`..\.venv\Scripts\`). No commits, no migrate, no ingest, no API, no real Anthropic call.

- [x] 1. Baseline and Guide (R1)
  - Prove the toolchain on the unchanged tree: `ruff check .` in `backend`.
  - Write `docs/BRING_YOUR_OWN_GHOST.md` from `ingest/bundle.py`, `ingest_cli.py`, `config.py`.
  - Check: the guide names every limit constant value and the three "not supported" items.
  - _Requirements: 1.1, 1.2, 1.3, 1.4_

- [x] 2. Exporter script (R2)
  - Create `scripts/git_to_bundle.py` per design.
  - Check: `ruff check`, `ruff format --check` on the file, `mypy` clean.
  - _Requirements: 2.1 to 2.8_

- [x] 3. Tests with a real temporary repo (R3)
  - Create `backend/tests/unit/test_git_to_bundle.py`.
  - Check: the focused tests pass, ruff and mypy clean.
  - _Requirements: 3.1 to 3.5_

- [x] 4. DEV_SETUP pointer (R4.1)
  - Re-read `docs/DEV_SETUP.md` right before editing; append only.
  - Check: the original bytes are an unchanged prefix of the new file.
  - _Requirements: 4.1_

- [x] 5. Mutation checks with restore proofs (R4.2)
  - Mutate the author filter, then the email scrub; run the focused tests each time; restore.
  - Check: tests fail under both mutations; SHA-256 before equals after restore.
  - _Requirements: 4.2_

- [x] 6. Quick gate and hand-off
  - One at a time: `ruff check`, `ruff format --check`, `mypy`, `lint-imports`, focused tests.
  - Report files created, results, and the PowerShell commands for this repository.
  - _Requirements: all_

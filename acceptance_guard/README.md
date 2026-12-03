# Acceptance Test Integrity Guard

This directory implements the **TEST INTEGRITY GUARD** for the `decision-knowledge-mvp` project.

## Integrity Policy & Invariants
1. **Immutable Baseline Tests:** All baseline test files under `backend/tests/`, `backend/test_live_e2e_integration.py`, and `frontend/src/test/` are cryptographically pinned with SHA256 hashes recorded in `manifest.json`.
2. **Strict Verification:** Before and after any implementation work, test file hashes must match the recorded baseline. If any test file is altered, weakened, skipped, or deleted, execution halts immediately with:
   ```
   TEST INTEGRITY VIOLATION
   ```
3. **No Artificial Passes:** Tests must be executed using the actual project runners (`pytest`, `vitest`, `python`) and report real exit codes. Tests that are not executed can never be marked as PASS.
4. **Failure Resolution Protocol:** If an acceptance test fails:
   - Identify the failed assertion.
   - Find the root cause in application code.
   - Fix the application code.
   - Rerun the unchanged test.
   - *Never modify the test to force a pass.*

## Directory Structure
- `manifest.json`: Cryptographic ledger recording SHA256 hashes, file sizes, and expected test results.
- `baseline/`: A read-only pristine copy of all baseline test files at initialization.
- `verify_integrity.py`: Automated enforcement script.

## Verification Commands

### 1. Verify Baseline Hashes Only
```powershell
python acceptance_guard/verify_integrity.py
```

### 2. Verify Hashes & Run All Test Suites
```powershell
python acceptance_guard/verify_integrity.py --run
```

### 3. Verify Hashes & Run Backend Pytest Suite Only
```powershell
python acceptance_guard/verify_integrity.py --backend
```

### 4. Verify Hashes & Run Frontend Vitest Suite Only
```powershell
python acceptance_guard/verify_integrity.py --frontend
```

### 5. Verify Hashes & Run Live PostgreSQL E2E Suite Only
```powershell
python acceptance_guard/verify_integrity.py --e2e
```

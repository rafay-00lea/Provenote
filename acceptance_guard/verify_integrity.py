"""
TEST INTEGRITY GUARD — Verification and Enforcement Engine

Enforces:
1. Verification that all baseline acceptance test files match recorded SHA256 hashes.
2. Immediate termination and report of "TEST INTEGRITY VIOLATION" upon any deviation.
3. Execution of tests using actual project runners (pytest, vitest, python).
4. Real exit code and output capture without artificial passes.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUARD_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = GUARD_DIR / "manifest.json"


def compute_sha256(filepath: Path) -> str:
    """Compute uppercase SHA256 hash of a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().upper()


def verify_file_hashes() -> tuple[bool, list[str]]:
    """Verify all baseline files match their recorded SHA256 hash."""
    if not MANIFEST_PATH.exists():
        return False, [f"Manifest file not found: {MANIFEST_PATH}"]

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    baseline_files = manifest.get("baseline_files", {})
    violations = []

    print("=================================================================")
    print("           TEST INTEGRITY GUARD — HASH VERIFICATION              ")
    print("=================================================================")

    for rel_path, meta in baseline_files.items():
        actual_path = REPO_ROOT / rel_path
        expected_hash = meta["sha256"]

        if not actual_path.exists():
            violations.append(
                f"MISSING: Baseline test file '{rel_path}' does not exist on disk."
            )
            continue

        actual_hash = compute_sha256(actual_path)
        if actual_hash != expected_hash:
            violations.append(
                f"TAMPERED: Baseline test file '{rel_path}' has modified content!\n"
                f"  Expected SHA256: {expected_hash}\n"
                f"  Actual SHA256:   {actual_hash}"
            )
        else:
            print(f"  [OK] {rel_path} (SHA256: {actual_hash[:16]}...)")

    if violations:
        print("\n" + "=" * 65)
        print("                 !!! TEST INTEGRITY VIOLATION !!!                ")
        print("=================================================================")
        for v in violations:
            print(f"  ERROR: {v}")
        print("=================================================================\n")
        return False, violations

    print("\n  >>> All baseline test file hashes verified intact and immutable.\n")
    return True, []


def run_test_suite(suite_name: str, command: str, cwd: Path) -> tuple[int, str]:
    """Execute a real test runner command and capture output and exit code."""
    print(f"\n--- Running Suite: {suite_name} ---")
    print(f"Command: {command}")
    print(f"Working Directory: {cwd}\n")

    res = subprocess.run(
        command,
        cwd=str(cwd),
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    print(res.stdout)
    return res.returncode, res.stdout


def main():
    run_all = "--run" in sys.argv
    run_backend = "--backend" in sys.argv or run_all
    run_frontend = "--frontend" in sys.argv or run_all
    run_e2e = "--e2e" in sys.argv or run_all

    # 1. Enforce Test Integrity Hashes First
    ok, violations = verify_file_hashes()
    if not ok:
        print("TEST INTEGRITY VIOLATION: Aborting execution due to altered baseline tests.")
        sys.exit(1)

    if not (run_backend or run_frontend or run_e2e):
        print("Integrity check passed. To execute test suites, run with --run (or --backend, --frontend, --e2e).")
        sys.exit(0)

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    results = {}

    # 2. Run Backend Pytest Suite
    if run_backend:
        backend_cfg = manifest["expected_results"]["backend_pytest"]
        python_exe = REPO_ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
        pytest_cmd = f'"{python_exe}" -m pytest tests -v'
        code, out = run_test_suite("Backend Pytest Suite", pytest_cmd, REPO_ROOT / "backend")
        results["backend_pytest"] = {
            "exit_code": code,
            "status": "PASS" if code == 0 and "passed" in out else "FAIL",
            "required_exit_code": backend_cfg["expected_exit_code"],
        }
        if code != 0:
            print(f"FAILED: Backend pytest exited with code {code}")
            sys.exit(code)

    # 3. Run Backend Live PostgreSQL E2E Suite
    if run_e2e:
        e2e_cfg = manifest["expected_results"]["backend_live_e2e"]
        python_exe = REPO_ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
        e2e_cmd = f'"{python_exe}" test_live_e2e_integration.py'
        code, out = run_test_suite("Backend Live PostgreSQL E2E Suite", e2e_cmd, REPO_ROOT / "backend")
        results["backend_live_e2e"] = {
            "exit_code": code,
            "status": "PASS" if code == 0 and "FINAL INTEGRATION SUMMARY" in out else "FAIL",
            "required_exit_code": e2e_cfg["expected_exit_code"],
        }
        if code != 0:
            print(f"FAILED: Live E2E exited with code {code}")
            sys.exit(code)

    # 4. Run Frontend Vitest Suite
    if run_frontend:
        frontend_cfg = manifest["expected_results"]["frontend_vitest"]
        vitest_cmd = "npm run test"
        code, out = run_test_suite("Frontend Vitest Suite", vitest_cmd, REPO_ROOT / "frontend")
        results["frontend_vitest"] = {
            "exit_code": code,
            "status": "PASS" if code == 0 and "passed" in out else "FAIL",
            "required_exit_code": frontend_cfg["expected_exit_code"],
        }
        if code != 0:
            print(f"FAILED: Frontend vitest exited with code {code}")
            sys.exit(code)

    print("\n=================================================================")
    print("         TEST INTEGRITY GUARD — FINAL EXECUTION SUMMARY          ")
    print("=================================================================")
    for suite, res in results.items():
        print(f"  {suite:25}: {res['status']} (Exit Code: {res['exit_code']})")
    print("=================================================================\n")


if __name__ == "__main__":
    main()

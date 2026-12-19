import subprocess
import sys


def test_cached_baseline_regression(package_root):

    script = (
        package_root
        / "tests"
        / "cached_regression_runner.py"
    )

    fixture = (
        package_root
        / "fixtures"
        / "baseline_tracking_cache.json"
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tests.cached_regression_runner",
            str(package_root),
            str(fixture)
        ],
        cwd=package_root,
        capture_output=True,
        text=True,
        timeout=180
    )

    assert result.returncode == 0, (
        result.stdout + "\n" + result.stderr
    )

    assert (
        "PASS: All 15 cached regression checks matched."
        in result.stdout
    )

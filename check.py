"""Run the same local checks as CI, using the project's installed dependencies."""

import os
import shutil
import subprocess
import sys

from run import PYTHON, ROOT


def main() -> int:
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    web = ROOT / "frontend"
    if not PYTHON.is_file() or not npm or not (web / "node_modules/.bin").is_dir():
        print(
            "Prepare the project first: py -3.15 run.py --setup-only", file=sys.stderr
        )
        return 1

    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("MARKETFLOW_", "DEEPSEEK_", "KIMI_", "COMPATIBLE_"))
        and key not in {"LOCAL_MODEL", "LOCAL_BASE_URL"}
        and key not in {"MF_ART_FIXTURE", "MF_POSTER_FIXTURE", "MF_PLAN_FIXTURE"}
    }
    env["PYTHONUTF8"] = "1"
    checks = [
        (ROOT, [PYTHON, "-m", "pip", "check"]),
        (ROOT, [PYTHON, "-m", "ruff", "check", "backend", "run.py", "check.py"]),
        (
            ROOT,
            [
                PYTHON,
                "-m",
                "ruff",
                "format",
                "--check",
                "backend",
                "run.py",
                "check.py",
            ],
        ),
        (ROOT, [PYTHON, "-m", "pytest", "backend", "-q"]),
        (ROOT, [PYTHON, "-m", "pytest", "windows", "-q"]),
        (web, [npm, "run", "build"]),
        (web, [npm, "test"]),
    ]
    for index, (folder, command) in enumerate(checks, start=1):
        print(f"[{index}/{len(checks)}] {' '.join(map(str, command[1:]))}", flush=True)
        result = subprocess.run(command, cwd=folder, env=env, check=False)
        if result.returncode:
            return result.returncode
    print("All MarketFlow checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

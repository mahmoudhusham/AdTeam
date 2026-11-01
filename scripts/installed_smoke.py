"""Installed-app smoke test (§13): install AdTeam-Setup.exe silently, run the Playwright suite
against the installed AdTeam.exe, then uninstall it silently.

    uv run python scripts/installed_smoke.py dist/AdTeam-Setup.exe [--keep] [-- pytest args]
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    args = sys.argv[1:]
    extra = args[args.index("--") + 1:] if "--" in args else []
    args = args[: args.index("--")] if "--" in args else args
    setup = Path(args[0]).resolve()
    keep = "--keep" in args
    target = Path(tempfile.mkdtemp(prefix="adteam-installed-")) / "AdTeam"
    t = time.time()
    r = subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                        f"/DIR={target}", f"/LOG={target.parent / 'install.log'}"], timeout=1800)
    exe = target / "AdTeam.exe"
    print(f"installer exit {r.returncode} in {time.time() - t:.0f} s; {exe} exists: {exe.exists()}", flush=True)
    if r.returncode != 0 or not exe.exists():
        return 1
    try:
        # Real voice in the installed exe (the e2e suite's fake team has none): a bad bundled DLL
        # crashes here. Uses this PC's voice add-on if it has one; without it only the libraries load.
        result = target.parent / "self_check.json"
        r = subprocess.run([str(exe), "--self-check", str(result)], timeout=600)
        print(f"self-check exit {r.returncode}: {result.read_text() if result.exists() else 'no result'}", flush=True)
        if r.returncode != 0 or not result.exists():
            return 1
        env = {**os.environ, "ADTEAM_E2E_EXE": str(exe)}
        return subprocess.run([sys.executable, "-m", "pytest", "-m", "e2e", "tests/e2e", "-q", *extra],
                              cwd=ROOT, env=env).returncode
    finally:
        if not keep:
            unins = target / "unins000.exe"
            if unins.exists():
                subprocess.run([str(unins), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=600)
                print("uninstalled", flush=True)


if __name__ == "__main__":
    sys.exit(main())

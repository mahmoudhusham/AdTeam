"""Run a command with the project's portable Node.js on PATH (developer machines only).

    uv run python scripts/dev_env.py npm --prefix frontend install

Node lives in %LOCALAPPDATA%/AdTeam-dev/node (installed without admin rights). If it is not
there, the system Node on PATH is used.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def node_dir() -> Path | None:
    base = os.environ.get("LOCALAPPDATA")
    if base and (Path(base) / "AdTeam-dev" / "node" / "node.exe").exists():
        return Path(base) / "AdTeam-dev" / "node"
    return None


def env() -> dict[str, str]:
    e = dict(os.environ)
    nd = node_dir()
    if nd:
        e["PATH"] = str(nd) + os.pathsep + e.get("PATH", "")
    return e


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    e = env()
    exe = None
    if sys.platform == "win32":  # node ships both "npm" (a shell script) and "npm.cmd"
        for ext in (".cmd", ".exe", ".bat"):
            exe = exe or shutil.which(argv[0] + ext, path=e["PATH"])
    exe = exe or shutil.which(argv[0], path=e["PATH"]) or argv[0]
    return subprocess.call([exe, *argv[1:]], env=e)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

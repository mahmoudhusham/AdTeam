"""Build AdTeam-Setup.exe: frontend -> icon + guide pictures -> PyInstaller onedir -> Inno Setup.

    uv run python scripts/build_installer.py [--skip-frontend] [--skip-pyinstaller]

Needs Inno Setup 6 (ISCC.exe): set INNO_ISCC, or it is looked up in the usual places including the
per-user dev copy in %LOCALAPPDATA%\AdTeam-dev\InnoSetup6. Output: dist\AdTeam-Setup.exe.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD, DIST = ROOT / "build", ROOT / "dist"
sys.path.insert(0, str(ROOT))


def version() -> str:
    from adteam.maintenance import VERSION

    return VERSION


def run(cmd: list[str], **kw) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def make_icon(out: Path) -> None:
    """The app's logo mark (two people on a teal tile) as a multi-size .ico."""
    from PIL import Image, ImageDraw

    s = 256
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=64, fill="#0f766e")
    d.ellipse((64, 72, 128, 136), fill="white")
    d.ellipse((136, 72, 200, 136), fill=(255, 255, 255, 180))
    d.arc((40, 160, 152, 260), 200, 340, fill="white", width=16)
    d.arc((112, 160, 224, 260), 200, 340, fill="white", width=16)
    im.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def guide_pictures() -> None:
    """Copy the screenshots the user guide shows into docs/guide (bundled; the rest are not)."""
    text = (ROOT / "docs" / "USER_GUIDE.md").read_text(encoding="utf-8")
    dest = ROOT / "docs" / "guide"
    dest.mkdir(exist_ok=True)
    for name in re.findall(r"!\[[^\]]*\]\(([^)]+\.png)\)", text):
        src = ROOT / "docs" / "screenshots" / Path(name).name
        if src.exists():
            shutil.copy2(src, dest / src.name)
        elif not (dest / Path(name).name).exists():
            print(f"warning: guide picture {name} not found (run the e2e suite first)")


def version_file(v: str) -> Path:
    nums = tuple(int(x) for x in v.split(".")) + (0,)
    f = BUILD / "version_info.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'AdTeam'), StringStruct('FileDescription', 'AdTeam'),
    StringStruct('FileVersion', '{v}'), StringStruct('ProductName', 'AdTeam'),
    StringStruct('ProductVersion', '{v}'), StringStruct('OriginalFilename', 'AdTeam.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="utf-8")
    return f


def iscc() -> str:
    cands = [os.environ.get("INNO_ISCC", ""),
             str(Path(os.environ.get("LOCALAPPDATA", "")) / "AdTeam-dev" / "InnoSetup6" / "ISCC.exe"),
             str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"),
             r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", shutil.which("ISCC") or ""]
    for c in cands:
        if c and Path(c).is_file():
            return c
    raise SystemExit("Inno Setup 6 (ISCC.exe) not found. Set INNO_ISCC.")


def check_runtime(internal: Path) -> None:
    """Refuse to package an old C++ runtime: native libraries crash in it (see desktop/adteam.spec)."""
    import pefile

    pe = pefile.PE(str(internal / "msvcp140.dll"), fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
    ms = pe.VS_FIXEDFILEINFO[0].FileVersionMS
    major, minor = ms >> 16, ms & 0xFFFF
    pe.close()
    if (major, minor) < (14, 40):
        raise SystemExit(f"The bundled msvcp140.dll is {major}.{minor}, older than 14.40.")
    print(f"C++ runtime: msvcp140.dll {major}.{minor}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-frontend", action="store_true")
    ap.add_argument("--skip-pyinstaller", action="store_true")
    a = ap.parse_args()
    v = version()
    if not a.skip_frontend:
        run([sys.executable, str(ROOT / "scripts" / "dev_env.py"), "npm", "--prefix", "frontend", "run", "build"], cwd=ROOT)
    ico = ROOT / "desktop" / "adteam.ico"
    if not ico.exists():
        make_icon(ico)
    guide_pictures()
    version_file(v)
    if not a.skip_pyinstaller:
        run([sys.executable, "-m", "PyInstaller", str(ROOT / "desktop" / "adteam.spec"), "--noconfirm",
             "--distpath", str(BUILD / "pyinstaller"), "--workpath", str(BUILD / "work")], cwd=ROOT)
    check_runtime(BUILD / "pyinstaller" / "AdTeam" / "_internal")
    DIST.mkdir(exist_ok=True)
    run([iscc(), f"/DAppVersion={v}", f"/DSourceDir={BUILD / 'pyinstaller' / 'AdTeam'}",
         f"/DOutDir={DIST}", str(ROOT / "desktop" / "installer.iss")], cwd=ROOT)
    out = DIST / "AdTeam-Setup.exe"
    print(f"Built {out} ({out.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()

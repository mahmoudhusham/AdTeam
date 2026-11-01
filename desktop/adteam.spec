# PyInstaller spec (onedir) for the installed AdTeam app. Built by scripts/build_installer.py.
# -*- mode: python -*-
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 - SPECPATH is set by PyInstaller

datas = [
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    (str(ROOT / "playbooks"), "playbooks"),
    (str(ROOT / "data"), "data"),
    (str(ROOT / "examples"), "examples"),
    (str(ROOT / "team.yaml"), "."),
    (str(ROOT / "docs" / "USER_GUIDE.md"), "docs"),
    (str(ROOT / "docs" / "guide"), "docs/guide"),
]
binaries = []
hiddenimports = [
    *collect_submodules("adteam"),
    "langchain_ollama", "langchain_anthropic", "langchain_openai",  # init_chat_model imports by name
    "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on",
    "langgraph.checkpoint.sqlite",
]
# Packages with data files, binaries or dynamic imports.
for pkg in ("mlflow", "kokoro_onnx", "espeakng_loader", "phonemizer", "imageio_ffmpeg", "moviepy",
            "onnxruntime", "openvino", "openvino_genai", "openvino_tokenizers", "webview",
            "desktop_notifier", "sse_starlette", "tiktoken", "tiktoken_ext", "language_tags",
            "segments", "csvw", "babel", "certifi"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:  # noqa: BLE001 - optional package not installed
        continue
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += collect_submodules("winrt")

a = Analysis(  # noqa: F821
    [str(ROOT / "desktop" / "launch.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "playwright", "ruff", "IPython", "notebook", "torch",
              "tensorflow", "matplotlib.tests", "numpy.tests", "scipy.tests"],
    noarchive=False,
    # scipy.stats' module-level "for obj in [s for s in dir() ...]: ...; del obj" breaks when run
    # from PyInstaller's archive on Python 3.12.0 (NameError). As plain .py files it imports fine.
    module_collection_mode={"scipy": "py"},
)
# PyInstaller takes the C++ runtime from the first match on PATH, which can be years old (a Java 8
# install here gave msvcp140 14.16). Newer native libraries then crash in it with an access
# violation (onnxruntime, used by the voice), so always ship the current system copy.
SYSTEM32 = Path(os.environ["WINDIR"]) / "System32"
VC_RUNTIME = {"msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
              "msvcp140_codecvt_ids.dll", "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll"}
a.binaries = [(d, str(SYSTEM32 / d), t) if d.lower() in VC_RUNTIME and (SYSTEM32 / d).is_file() else (d, s, t)
              for d, s, t in a.binaries]
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AdTeam",
    icon=str(ROOT / "desktop" / "adteam.ico"),
    console=False,
    version=str(ROOT / "build" / "version_info.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="AdTeam")  # noqa: F821

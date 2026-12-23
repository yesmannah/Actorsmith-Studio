"""Builds the release: python tools/make_dist.py [--out DIR] [--zip]

    Actorsmith Studio/
        Actorsmith Studio.exe   start here
        Setup Engine.bat        once, for step 1 (Vivo's AI engine)
        studio/                 this program
        programs/               the four programs, as committed in their repositories (no tests)
        python/qt, python/tk    a Python with PySide6 for Studio, Vivo and One Click Retarget; one with Tk for Lissom and AutoRig
        blender/                Blender 3.6

It runs on a PC that has neither Python nor Blender. Everything is copied from this PC, nothing is downloaded. The
programs come from the last commit, so commit first. No AI model, take or library goes in; a file that mentions this
PC's user folder stops the build.

Run it with One Click Retarget's Python (or any other).
"""
import argparse
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from studio import __version__, tools  # noqa: E402

NAMES = {"vivo": "Vivo_VideoMocap", "lissom": "Lissom", "autorig": "AutoRig", "ocr": "OneClickRetarget"}
LEAVE_OUT = re.compile(r"^(tests?|test_data|docs|samples|third_party_build|\.git.*|.*\.lnk|.*\.spec|build_exe\.ps1|Build Release\.bat)(/|$)")
STUDIO = ["studio", "icons", "README.md", "LICENSE", "THIRD_PARTY.md", "docs"]
QT_PACKAGES = ["PySide6", "shiboken6", "numpy", "numpy.libs", "OpenGL", "cv2"]
QT_INFO = ("pyside6", "shiboken6", "numpy", "pyopengl", "opencv")
# of Qt only what a program with windows and OpenGL uses: no QML, no Designer, no tools, no translations
QT_SKIP = re.compile(r"(Quick|Qml|Designer|Labs|Lottie|Qt6Help|Qt6Test|Qt6Sql|\.exe$|\.pyi$|\.lib$|^qml$|^translations$|^examples$|^include$|"
                     r"^typesystems$|^metatypes$|^glue$|^doc$|^scripts$|^__pycache__$)")
SETUP = """@echo off
rem Sets up the AI engine for "Motion from Video" (about 15 GB, run once; safe to run again).
set "BLENDER_EXE=%~dp0blender\\blender.exe"
call "%~dp0programs\\Vivo_VideoMocap\\Setup Engine.bat" %*
"""


def size_mb(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e6


def committed(repo: str, out: Path, skip=lambda name: False) -> str:
    """The files of the last commit of a repository. Returns the commit."""
    if subprocess.run(["git", "-C", repo, "status", "--porcelain"], capture_output=True, text=True).stdout.strip():
        sys.exit(f"{repo} has changes that are not committed")
    data = subprocess.run(["git", "-C", repo, "archive", "--format=tar", "HEAD"], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(out, [m for m in tar.getmembers() if not skip(m.name)], filter="data")
    return subprocess.run(["git", "-C", repo, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()


def copy_qt_python(venv: Path, out: Path) -> None:
    home = re.search(r"^home *= *(.+)$", (venv / "pyvenv.cfg").read_text(encoding="utf-8"), re.M).group(1).strip()
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pdb", "test", "tests", "idlelib", "turtledemo", "ensurepip", "site-packages",
                                  "tkinter", "lib2to3", "_tkinter.pyd", "tcl86t.dll", "tk86t.dll", "EXTERNALLY-MANAGED")
    out.mkdir(parents=True)
    for name in ("DLLs", "Lib"):
        shutil.copytree(Path(home) / name, out / name, ignore=skip)
    for f in Path(home).iterdir():
        if f.suffix.lower() in (".exe", ".dll") or f.name == "LICENSE.txt":
            shutil.copy2(f, out)
    site, to = venv / "Lib" / "site-packages", out / "Lib" / "site-packages"
    for name in QT_PACKAGES:
        ignore = (lambda folder, names: [n for n in names if QT_SKIP.search(n)]) if name == "PySide6" else shutil.ignore_patterns("__pycache__", "tests", "*.pyi", "*.lib")
        shutil.copytree(site / name, to / name, ignore=ignore)
    for info in site.glob("*.dist-info"):
        if info.name.lower().startswith(QT_INFO):
            shutil.copytree(info, to / info.name, ignore=shutil.ignore_patterns("direct_url.json", "RECORD"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(HERE / "dist"))
    parser.add_argument("--zip", action="store_true", help="also write the zip")
    args = parser.parse_args()
    dist = Path(args.out).resolve() / "Actorsmith Studio"
    if dist.exists():
        sys.exit(f"{dist} already exists: remove it first")
    found = tools.find_tools()
    for key, tool in found.items():
        if not tool.folder:
            sys.exit(tool.problem())

    committed(str(HERE), dist, lambda name: name.split("/")[0] not in STUDIO + ["Actorsmith Studio.exe"])
    for key, name in NAMES.items():
        commit = committed(found[key].folder, dist / "programs" / name, LEAVE_OUT.match)
        print(f"{name:18} {commit}")
    (dist / "Setup Engine.bat").write_text(SETUP, encoding="ascii", newline="\r\n")

    # Lissom's own release script knows how to take a small Python with Tk out of its conda environment
    spec = importlib.util.spec_from_file_location("lissom_dist", Path(found["lissom"].folder) / "tools" / "make_dist.py")
    lissom = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lissom)
    lissom.CONDA = [name for name in lissom.CONDA if name != "zlib"]  # only headers: zlib.dll itself is in libzlib
    tk = dist / "python" / "tk"
    lissom.copy_python(str(Path(found["lissom"].python).parent), str(tk), False)
    for libs in (Path(found["lissom"].python).parent / "Lib" / "site-packages").glob("*.libs"):  # DLLs of packages from pip
        shutil.copytree(libs, tk / "Lib" / "site-packages" / libs.name)
    site = Path(tools.autorig_gui_python()).parent / "Lib" / "site-packages"
    for pattern in ("pyopengltk*", "tkinterdnd2*"):
        for package in site.glob(pattern):
            shutil.copytree(package, tk / "Lib" / "site-packages" / package.name, ignore=shutil.ignore_patterns("__pycache__", "direct_url.json", "RECORD"))
    copy_qt_python(Path(found["vivo"].folder) / ".venv", dist / "python" / "qt")

    blender = Path(os.environ.get("BLENDER_EXE") or r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")
    lissom.copy_blender(str(blender.parent), str(dist / "blender"))
    (dist / "blender" / "3.6" / "config").mkdir(exist_ok=True)  # portable: it leaves the user's own Blender settings alone
    (dist / "blender" / "3.6" / "config" / "README.txt").write_text("Keeps this Blender's settings in its own folder.\n", encoding="ascii")

    hits = [h for part in ("studio", "docs", "programs", "python") for h in lissom.home_paths(str(dist / part))]
    if hits:
        sys.exit("these files contain this PC's user folder name:\n  " + "\n  ".join(hits))
    for part in ("programs", "python", "blender"):
        print(f"{part:18} {size_mb(dist / part):6.0f} MB")
    print(f"{'total':18} {size_mb(dist):6.0f} MB  {dist}")
    if args.zip:
        make_zip(dist)


def make_zip(dist: Path) -> None:
    out = dist.parent / f"Actorsmith-Studio-{__version__}-win64.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for f in sorted(dist.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                archive.write(f, f"{dist.name}/{f.relative_to(dist).as_posix()}")
    print(f"{out}  {out.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()

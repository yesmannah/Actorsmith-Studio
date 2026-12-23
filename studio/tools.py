"""Finds the four programs Actorsmith Studio runs, and the Python each of them needs.

Every program keeps its own environment: Vivo VideoMocap its engine (PyTorch), Lissom Motion Refine
the conda environment "lissom", One Click Retarget its .venv, Rigsmith AutoRig only the standard library plus Blender.
Studio never imports them: it starts them as separate processes with their own command lines.

A folder can be fixed with an environment variable (STUDIO_VIVO, STUDIO_LISSOM, STUDIO_OCR, STUDIO_AUTORIG) or in
the window's settings; otherwise the programs are looked for next to the ActorsmithStudio folder.

A release (tools/make_dist.py) carries everything itself: programs/, two Pythons in python/ and Blender in blender/.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent.parent  # the folder holding ActorsmithStudio and the four programs
BUNDLE = HERE.parent / "programs"  # a release carries the programs itself
BUNDLED_PYTHON = {"vivo": "qt", "ocr": "qt", "lissom": "tk", "autorig": "tk"}  # folders in python/
BUNDLED_BLENDER = HERE.parent / "blender" / "blender.exe"


@dataclass
class Tool:
    key: str
    label: str
    folder: str = ""
    python: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.folder) and bool(self.python) and Path(self.python).is_file()

    def problem(self) -> str:
        if not self.folder:
            return f"{self.label} folder not found"
        if not self.python or not Path(self.python).is_file():
            if self.key == "vivo":
                return f"{self.label}: its AI engine is not set up yet (run Setup Engine.bat once)"
            return f"{self.label}: its Python environment was not found"
        return ""


# what marks each program's folder
MARKS = {
    "vivo": ("pipeline/run_all.py", "pipeline/motion_format.py"),
    "lissom": ("core/pipeline.py", "core/feet.py", "refine.py"),
    "ocr": ("oneclickretarget/cli.py", "oneclickretarget/io_motion.py"),
    "autorig": ("autorig_engine.py", "autorig_core.py"),
}
LABELS = {"vivo": "Vivo VideoMocap", "lissom": "Lissom Motion Refine", "ocr": "One Click Retarget", "autorig": "Rigsmith AutoRig"}
ENV = {"vivo": "STUDIO_VIVO", "lissom": "STUDIO_LISSOM", "ocr": "STUDIO_OCR", "autorig": "STUDIO_AUTORIG"}


def is_tool(key: str, folder: str | Path | None) -> bool:
    return bool(folder) and all((Path(folder) / mark).is_file() for mark in MARKS[key])


def find_folder(key: str, saved: str | None = None) -> str:
    for candidate in (saved, os.environ.get(ENV[key])):
        if is_tool(key, candidate):
            return str(Path(candidate).resolve())
    if BUNDLE.is_dir():
        for folder in sorted(BUNDLE.iterdir()):
            if is_tool(key, folder):
                return str(folder.resolve())
    found: list[Path] = []
    for pattern in ("*", "*/*", "*/*/*"):
        try:
            found += [p for p in WORKSPACE.glob(pattern) if p.is_dir() and is_tool(key, p)]
        except OSError:
            continue
    if not found:
        return ""
    # a git checkout before a release copy, then the most recently changed
    best = max(found, key=lambda p: ((p / ".git").exists(), (p / MARKS[key][0]).stat().st_mtime))
    return str(best.resolve())


def conda_roots() -> list[Path]:
    home = Path.home()
    roots = [home / "miniconda3", home / "anaconda3", home / "miniforge3", home / "mambaforge",
             Path(os.environ.get("LOCALAPPDATA", "")) / "miniconda3", Path("C:/ProgramData/miniconda3"),
             Path("C:/ProgramData/anaconda3")]
    prefix = os.environ.get("CONDA_PREFIX")
    if prefix:
        roots.insert(0, Path(prefix).parent.parent if Path(prefix).parent.name == "envs" else Path(prefix))
    return roots


def conda_python(*envs: str) -> str:
    exe = "python.exe" if os.name == "nt" else "bin/python"
    for env in envs:
        for root in conda_roots():
            path = root / "envs" / env / exe
            if path.is_file():
                return str(path)
    return ""


def bundled_python(key: str, folder: str | Path | None) -> str:
    """The release's own Python for a program of its programs/ folder; empty for a program from elsewhere."""
    python = HERE.parent / "python" / BUNDLED_PYTHON[key] / "python.exe"
    if folder and python.is_file() and BUNDLE.resolve() in Path(folder).resolve().parents:
        return str(python)
    return ""


def find_python(key: str, folder: str, saved: str | None = None) -> str:
    if saved and Path(saved).is_file():
        return saved
    if not folder:
        return ""
    root = Path(folder)
    if key == "vivo":
        for base in [root, *root.parents][:3]:
            exe = base / "engine" / "env" / "python.exe"
            if exe.is_file():
                return str(exe)
        if bundled_python(key, folder):  # its engine is not set up yet: nobody else's will do
            return ""
        return conda_python("mocap")
    if bundled_python(key, folder):
        return bundled_python(key, folder)
    if key == "lissom":
        return conda_python("lissom", "mocap") or sys.executable  # the refinement itself needs only numpy
    if key == "ocr":
        for exe in (root / ".venv" / "Scripts" / "python.exe", root / ".venv" / "bin" / "python"):
            if exe.is_file():
                return str(exe)
        return sys.executable
    return sys.executable  # AutoRig's launcher uses the standard library only; the work happens in Blender


def find_tools(saved: dict | None = None) -> dict[str, Tool]:
    saved = saved or {}
    tools = {}
    for key in MARKS:
        folder = find_folder(key, saved.get(f"{key}_dir"))
        tools[key] = Tool(key, LABELS[key], folder, find_python(key, folder, saved.get(f"{key}_python")))
    return tools


def process_env(python: str) -> dict:
    """Environment for a child process: its own conda folders first on PATH, nothing of Studio's Python leaking in."""
    env = dict(os.environ)
    env.update(PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1")
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    if BUNDLED_BLENDER.is_file():
        for name in ("BLENDER_EXE", "BLENDER_PATH", "OCR_BLENDER"):  # as Vivo and Lissom, AutoRig, One Click Retarget call it
            env.setdefault(name, str(BUNDLED_BLENDER))
    root = Path(python).parent
    extra = [root / "Library" / "bin", root / "Scripts", root]
    env["PATH"] = os.pathsep.join([str(p) for p in extra] + [env.get("PATH", "")])
    return env


# ------------------------------------------------------------------------------------- the programs' own windows

def autorig_gui_python(saved: str | None = None) -> str:
    """A Python for Rigsmith AutoRig's window: tkinter plus its viewport libraries (pyopengltk)."""
    candidates = [saved, os.environ.get("STUDIO_AUTORIG_PYTHON")]
    for root in conda_roots():
        candidates.append(str(root / "python.exe"))
    candidates.append(sys.executable)
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and (Path(candidate).parent / "Lib" / "site-packages" / "pyopengltk").is_dir():
            return candidate
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return ""


def gui_python(tool: Tool, saved: str | None = None) -> str:
    """The Python that runs the program's own window (the same one its own start script uses)."""
    folder = Path(tool.folder) if tool.folder else None
    if bundled_python(tool.key, folder):
        return saved or bundled_python(tool.key, folder)
    if tool.key in ("vivo", "ocr") and folder and (folder / ".venv" / "Scripts" / "python.exe").is_file():
        return str(folder / ".venv" / "Scripts" / "python.exe")
    if tool.key == "autorig":
        return autorig_gui_python(saved)
    return tool.python  # Lissom: its conda environment


def gui_command(tool: Tool, files: list[str] | None = None, saved_python: str | None = None) -> tuple[list[str], str]:
    """The command line that opens the program's own window, as its own start script does, with files loaded."""
    from .embed import pythonw

    files = [str(f) for f in (files or []) if f]
    python = gui_python(tool, saved_python)
    if not tool.folder or not python:
        return [], ""
    py = pythonw(python)
    folder = tool.folder
    if tool.key == "vivo":  # run_app.bat
        return [py, os.path.join(folder, "run.py"), *files], folder
    if tool.key == "lissom":  # Lissom Motion Refine.bat
        return [py, os.path.join(folder, "gui.py"), *files[:1]], folder
    if tool.key == "ocr":  # run.bat: source and target
        return [py, "-m", "oneclickretarget", *files[:2]], folder
    if tool.key == "autorig":  # Rigsmith AutoRig.pyw
        return [py, os.path.join(folder, "Rigsmith AutoRig.pyw"), *files[:1]], folder
    return [], ""

"""The four steps of Actorsmith Studio, each usable on its own or chained in a project.

    capture   video          -> *.motion.npz, one per person          (Vivo VideoMocap)
    clean     motion files   -> cleaned motion files                   (Lissom Motion Refine)
    character mesh or rig    -> a rigged character                     (Rigsmith AutoRig, or the file as it is)
    retarget  motions + rig  -> the character animated, FBX/GLB/BVH    (One Click Retarget)

A step is given its input files, its settings and an output folder, and returns the files it made. It knows
nothing of the other steps: chaining, and redoing only what changed, is the project's job (project.py).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .tools import Tool, process_env

Log = Callable[[str], None]

VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm")
MOTION_EXTS = (".npz", ".fbx", ".bvh")
MESH_EXTS = (".fbx", ".obj", ".glb", ".gltf", ".vrm", ".blend", ".dae", ".stl", ".ply")
CHARACTER_EXTS = (".fbx", ".glb", ".gltf", ".vrm", ".bvh")


class StepError(Exception):
    pass


class Cancelled(StepError):
    pass


@dataclass
class Job:
    """One running child process; cancel() stops it from another thread."""

    proc: subprocess.Popen | None = None
    cancelled: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)

    def cancel(self) -> None:
        with self.lock:
            self.cancelled = True
            if self.proc and self.proc.poll() is None:
                if os.name == "nt":  # the whole tree: Vivo and AutoRig start Python and Blender children
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True)
                else:
                    self.proc.kill()


def run(tool: Tool, args: list[str], log: Log, job: Job | None = None, cwd: str | None = None) -> list[str]:
    """Runs the tool's Python with args, passing each output line to log. Returns the lines."""
    if not tool.ok:
        raise StepError(tool.problem())
    job = job or Job()
    cmd = [tool.python, *[str(a) for a in args]]
    flags = 0x08000000 if os.name == "nt" else 0  # no console window
    lines: list[str] = []
    with job.lock:
        if job.cancelled:
            raise Cancelled("stopped")
        job.proc = subprocess.Popen(cmd, cwd=cwd or tool.folder, env=process_env(tool.python), stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                    errors="replace", creationflags=flags)
    for line in job.proc.stdout:
        line = line.rstrip()
        lines.append(line)
        log(line)
    code = job.proc.wait()
    if job.cancelled:
        raise Cancelled("stopped")
    if code != 0:
        tail = "\n".join(lines[-8:])
        raise StepError(f"{tool.label} stopped with exit code {code}\n{tail}")
    return lines


def _check(paths: list[str], kinds: tuple[str, ...], what: str) -> list[str]:
    if not paths:
        raise StepError(f"no {what} given")
    out = []
    for path in paths:
        if not Path(path).is_file():
            raise StepError(f"{what} not found: {path}")
        if not path.lower().endswith(kinds):
            raise StepError(f"{Path(path).name} is not a {what} ({', '.join(kinds)})")
        out.append(str(Path(path).resolve()))
    return out


def _fresh(folder: str | Path) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def motion_name(path: str) -> str:
    name = Path(path).name
    for suffix in (".npz", ".motion", ".fbx", ".bvh"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
    return name


# ----------------------------------------------------------------------------------------------- capture

CAPTURE_DEFAULTS = {"people": 1, "f_mm": 0, "start": None, "end": None}


def capture(tool: Tool, video: str, out: str, settings: dict, log: Log, job: Job | None = None) -> list[str]:
    """Video -> one <take>.motion.npz per person (body, hands, feet on the floor; no Lissom cleanup here)."""
    (video,) = _check([video], VIDEO_EXTS, "video")
    s = {**CAPTURE_DEFAULTS, **(settings or {})}
    args = ["pipeline/run_all.py", "--video", video, "--refine", "off", "--no_render", "--no_export",
            "--people", int(s["people"])]
    if s.get("f_mm"):
        args += ["--f_mm", int(s["f_mm"])]
    if s.get("start") is not None:
        args += ["--start", f"{float(s['start']):g}"]
    if s.get("end") is not None:
        args += ["--end", f"{float(s['end']):g}"]
    lines = run(tool, args, log, job)
    take = next((ln.split("take:", 1)[1].strip() for ln in lines if ln.startswith("[run] take:")), Path(video).stem)
    gdir = Path(tool.folder) / "outputs" / take
    people = json.loads((gdir / "people.json").read_text(encoding="utf-8"))["people"] if (gdir / "people.json").is_file() else [{"dir": "."}]
    people = people[: int(s["people"])]
    out = _fresh(out)
    made = []
    for i, person in enumerate(people):
        pdir = (gdir / person["dir"]).resolve()
        name = take if i == 0 else f"{take}_p{i + 1}"
        run(tool, ["pipeline/stage_export.py", "--gvhmr_dir", pdir, "--name", name, "--no_fbx"], log, job)
        src = pdir / f"{name}.motion.npz"
        if not src.is_file():
            raise StepError(f"Vivo did not write {src}")
        dst = out / src.name
        shutil.copy2(src, dst)
        made.append(str(dst))
    log(f"[studio] capture: {len(made)} motion file(s) from {Path(video).name}")
    return made


# ------------------------------------------------------------------------------------------------- clean

CLEAN_DEFAULTS = {"smooth": None, "footlock": True, "despike": True, "fingers": True, "adapt": True}


def clean(tool: Tool, motions: list[str], out: str, settings: dict, log: Log, job: Job | None = None) -> list[str]:
    """Motion files -> cleaned copies (foot sliding, pops, jitter). A .npz stays .npz; FBX/BVH go through Blender."""
    motions = _check(motions, MOTION_EXTS, "motion file")
    s = {**CLEAN_DEFAULTS, **(settings or {})}
    out = _fresh(out)
    made = []
    for motion in motions:
        if motion.lower().endswith(".npz"):
            dst = out / f"{motion_name(motion)}.motion.npz"
        else:
            dst = out / f"{motion_name(motion)}_refined.fbx"
        args = ["refine.py", motion, dst]
        if s.get("smooth") is not None:
            args += ["--smooth", f"{float(s['smooth']):g}"]
        for key, flag in (("footlock", "--no-footlock"), ("despike", "--no-despike"), ("fingers", "--no-fingers"),
                          ("adapt", "--no-adapt")):
            if not s.get(key, True):
                args.append(flag)
        run(tool, args, log, job)
        if not dst.is_file():
            raise StepError(f"Lissom did not write {dst}")
        made.append(str(dst))
    log(f"[studio] clean: {len(made)} file(s)")
    return made


# --------------------------------------------------------------------------------------------- character

CHARACTER_DEFAULTS = {"rig": "auto", "fingers": 5, "preset": "unity", "formats": "fbx"}


def needs_rig(path: str, settings: dict | None = None) -> bool:
    """'auto': a model file is rigged by AutoRig unless it is already a character (has a skeleton)."""
    mode = (settings or {}).get("rig", "auto")
    if mode in ("yes", "no"):
        return mode == "yes"
    low = path.lower()
    if low.endswith((".obj", ".stl", ".ply", ".dae", ".blend")):
        return True
    if low.endswith(".bvh"):
        return False
    return not has_skeleton(path)


def has_skeleton(path: str) -> bool:
    """Cheap check without loading the file: glTF lists skins; an FBX names its bones 'LimbNode'."""
    low = path.lower()
    try:
        if low.endswith((".glb", ".vrm", ".gltf")):
            data = Path(path).read_bytes()[: 4 << 20]
            return b'"skins"' in data
        if low.endswith(".fbx"):
            return b"LimbNode" in Path(path).read_bytes()
    except OSError:
        pass
    return False


def character(tool: Tool | None, model: str, out: str, settings: dict, log: Log, job: Job | None = None) -> list[str]:
    """A model -> a rigged character. A file that already has a skeleton is used as it is."""
    (model,) = _check([model], MESH_EXTS + (".bvh",), "model")
    s = {**CHARACTER_DEFAULTS, **(settings or {})}
    if not needs_rig(model, s):
        log(f"[studio] character: {Path(model).name} already has a skeleton; used as it is")
        return [model]
    if tool is None:
        raise StepError("Rigsmith AutoRig is needed to rig a model without a skeleton")
    out = _fresh(out)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import autorig_engine as e; "
            "sys.exit(e.cli(sys.argv[2:]))")
    args = ["-c", code, tool.folder, model, "-o", out, "--formats", s["formats"], "--no-preview",
            "--fingers", int(s["fingers"]), "--preset", s["preset"], "-v"]
    run(tool, args, log, job)
    first = s["formats"].split(",")[0]
    rigged = out / f"{Path(model).stem}_rigged.{first}"
    if not rigged.is_file():
        raise StepError(f"AutoRig did not write {rigged.name}")
    log(f"[studio] character: rigged {rigged.name}")
    return [str(rigged)]


# ---------------------------------------------------------------------------------------------- retarget

RETARGET_DEFAULTS = {"format": "fbx", "ik": False, "suffix": "_RTG", "floor": True}


def retarget(tool: Tool, motions: list[str], target: str, out: str, settings: dict, log: Log, job: Job | None = None) -> list[str]:
    """Each motion onto the character. Writes <motion><suffix>.<format>."""
    motions = _check(motions, MOTION_EXTS + (".glb", ".gltf"), "motion file")
    (target,) = _check([target], CHARACTER_EXTS, "character")
    s = {**RETARGET_DEFAULTS, **(settings or {})}
    out = _fresh(out)
    made = []
    for motion in motions:
        args = ["-m", "oneclickretarget", motion, target, "-o", out, "--format", s["format"], "--suffix", s["suffix"]]
        if s.get("ik"):
            args.append("--ik")
        if not s.get("floor", True):
            args.append("--no-floor-match")
        lines = run(tool, args, log, job)
        # the animation keeps the source's own name: for a motion file, its file name
        written = [p for p in out.glob(f"*{s['suffix']}.{s['format']}") if p.stat().st_mtime >= Path(motion).stat().st_mtime - 1]
        name = f"{motion_name(motion)}{s['suffix']}.{s['format']}"
        if (out / name).is_file():
            made.append(str(out / name))
        elif written:
            made.append(str(max(written, key=lambda p: p.stat().st_mtime)))
        else:
            raise StepError("One Click Retarget wrote no file\n" + "\n".join(lines[-8:]))
    log(f"[studio] retarget: {len(made)} file(s)")
    return made

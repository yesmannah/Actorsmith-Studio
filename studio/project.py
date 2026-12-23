"""A Actorsmith Studio project: a folder holding every step's inputs, settings and results.

    <project>/studio_project.json
    <project>/1_capture/    <take>.motion.npz (one per person)
    <project>/2_clean/      the cleaned motions
    <project>/3_character/  the rigged character (when AutoRig made it)
    <project>/4_retarget/   the character with each motion: the files to use

Each step takes its input either from the step before it ("previous") or from files chosen for it, so any step can
be used on its own. A step is redone only when its inputs (files and their dates) or its settings changed since its
last run, or its results are gone; redoing a step makes the steps after it that use its results out of date too.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import steps
from .tools import Tool

FILE = "studio_project.json"
ORDER = ("capture", "clean", "character", "retarget")
LABELS = {"capture": "Motion from Video", "clean": "Clean Up", "character": "Character", "retarget": "Retarget"}
FOLDERS = {"capture": "1_capture", "clean": "2_clean", "character": "3_character", "retarget": "4_retarget"}
DEFAULTS = {"capture": steps.CAPTURE_DEFAULTS, "clean": steps.CLEAN_DEFAULTS,
            "character": steps.CHARACTER_DEFAULTS, "retarget": steps.RETARGET_DEFAULTS}
# which steps a step can take its input from: retarget takes motions from clean (or capture) and the character step
TOOL_OF = {"capture": "vivo", "clean": "lissom", "character": "autorig", "retarget": "ocr"}


def _stamp(path: str) -> str:
    try:
        st = os.stat(path)
        return f"{st.st_size}:{st.st_mtime_ns}"
    except OSError:
        return "missing"


class Project:
    def __init__(self, folder: str | Path):
        self.folder = Path(folder).resolve()
        self.data = {"steps": {key: self._blank(key) for key in ORDER}}
        path = self.folder / FILE
        if path.is_file():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            for key in ORDER:
                self.data["steps"][key].update(loaded.get("steps", {}).get(key, {}))
                self.data["steps"][key]["settings"] = {**DEFAULTS[key], **self.data["steps"][key].get("settings", {})}

    @staticmethod
    def _blank(key: str) -> dict:
        # "use": "previous" (the step before) or "files" (the files in "files")
        use = "files" if key in ("capture", "character") else "previous"
        return {"enabled": True, "use": use, "files": [], "settings": dict(DEFAULTS[key]), "last": None}

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.folder / (FILE + ".part")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.folder / FILE)

    def step(self, key: str) -> dict:
        return self.data["steps"][key]

    def out_dir(self, key: str) -> Path:
        return self.folder / FOLDERS[key]

    def outputs(self, key: str) -> list[str]:
        last = self.step(key).get("last") or {}
        return [p for p in last.get("outputs", []) if Path(p).is_file()]

    # ------------------------------------------------------------------ inputs

    def motion_source(self) -> str | None:
        """The step whose motions the retarget step uses: clean if it is on, else capture."""
        if self.step("clean")["enabled"]:
            return "clean"
        if self.step("capture")["enabled"]:
            return "capture"
        return None

    def inputs(self, key: str) -> dict[str, list[str]]:
        """The files a step works on now: {"main": [...]} and for retarget also {"character": [...]}."""
        st = self.step(key)
        if key == "retarget":
            if st["use"] == "previous":
                source = self.motion_source()
                motions = self.outputs(source) if source else []
            else:
                motions = list(st["files"])
            ch = self.step("character")
            character = self.outputs("character") if ch["enabled"] else list(st.get("character_files", []))
            return {"main": motions, "character": character}
        if st["use"] == "previous" and key != ORDER[0]:
            before = ORDER[ORDER.index(key) - 1]
            if key == "clean":
                return {"main": self.outputs("capture")}
            return {"main": self.outputs(before)}
        return {"main": list(st["files"])}

    def upstream(self, key: str) -> list[str]:
        """Steps whose results this step uses as it is set up now."""
        st = self.step(key)
        if key == "clean" and st["use"] == "previous":
            return ["capture"] if self.step("capture")["enabled"] else []
        if key == "retarget":
            ups = []
            if st["use"] == "previous" and self.motion_source():
                ups.append(self.motion_source())
            if self.step("character")["enabled"]:
                ups.append("character")
            return ups
        return []

    # ------------------------------------------------------------------- state

    def signature(self, key: str) -> dict:
        files = self.inputs(key)
        return {"inputs": {k: [[p, _stamp(p)] for p in v] for k, v in files.items()},
                "settings": self.step(key)["settings"]}

    def is_current(self, key: str) -> bool:
        st = self.step(key)
        last = st.get("last")
        if not last or not last.get("outputs"):
            return False
        if any(not Path(p).is_file() for p in last["outputs"]):
            return False
        if last.get("signature") != json.loads(json.dumps(self.signature(key))):
            return False
        return all(self.is_current(up) for up in self.upstream(key))

    def status(self, key: str) -> str:
        st = self.step(key)
        if not st["enabled"]:
            return "off"
        if self.is_current(key):
            return "done"
        if st.get("error"):
            return "failed"
        return "stale" if st.get("last") else "todo"

    # --------------------------------------------------------------------- run

    def run_step(self, key: str, tools: dict[str, Tool], log, job: steps.Job | None = None) -> list[str]:
        st = self.step(key)
        files = self.inputs(key)
        tool = tools.get(TOOL_OF[key])
        settings = st["settings"]
        out = str(self.out_dir(key))
        st["error"] = None
        try:
            if key == "capture":
                if len(files["main"]) != 1:
                    raise steps.StepError("choose one video")
                made = steps.capture(tool, files["main"][0], out, settings, log, job)
            elif key == "clean":
                made = steps.clean(tool, files["main"], out, settings, log, job)
            elif key == "character":
                if len(files["main"]) != 1:
                    raise steps.StepError("choose one model or character file")
                made = steps.character(tool if tool and tool.ok else None, files["main"][0], out, settings, log, job)
            else:
                if not files["character"]:
                    raise steps.StepError("no character: run the Character step or choose a character file")
                made = steps.retarget(tool, files["main"], files["character"][0], out, settings, log, job)
        except steps.StepError as error:
            st["error"] = str(error).splitlines()[0]
            self.save()
            raise
        st["last"] = {"outputs": made, "signature": json.loads(json.dumps(self.signature(key)))}
        self.save()
        return made

    def plan(self, start: str | None = None, only: bool = False) -> list[str]:
        """Steps to run: from start (or the first out-of-date step) to the end, skipping steps that are current."""
        keys = [k for k in ORDER if self.step(k)["enabled"]]
        if only and start:
            return [start]
        if start:
            keys = keys[keys.index(start):] if start in keys else []
            return [keys[0]] + [k for k in keys[1:] if not self.is_current(k) or keys[0] in self._all_upstream(k)]
        return [k for k in keys if not self.is_current(k)]

    def _all_upstream(self, key: str) -> set[str]:
        seen: set[str] = set()
        todo = list(self.upstream(key))
        while todo:
            k = todo.pop()
            if k not in seen:
                seen.add(k)
                todo += self.upstream(k)
        return seen

    def run(self, tools: dict[str, Tool], log, start: str | None = None, only: bool = False, job: steps.Job | None = None,
            on_step=None) -> list[str]:
        made: list[str] = []
        for key in self.plan(start, only):
            if on_step:
                on_step(key, "running")
            log(f"[studio] ===== {LABELS[key]} =====")
            try:
                made = self.run_step(key, tools, log, job)
            except steps.StepError:
                if on_step:
                    on_step(key, "failed")
                raise
            if on_step:
                on_step(key, "done")
        return made

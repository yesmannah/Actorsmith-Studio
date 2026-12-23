"""Actorsmith Studio from the command line.

Whole flow, in a project folder (only what changed is redone):
  python -m studio run PROJECT --video clip.mp4 --model hero.fbx [--from clean] [--no-clean]

One step on its own, on any files:
  python -m studio capture  clip.mp4            -o OUT [--people 2]
  python -m studio clean    take.motion.npz ... -o OUT [--smooth 0.15]
  python -m studio rig      mesh.obj            -o OUT
  python -m studio retarget take.motion.npz ... --character hero.fbx -o OUT [--format glb]

  python -m studio tools    (which programs and Pythons were found)
"""
from __future__ import annotations

import argparse
import sys

from . import steps
from .project import ORDER, Project
from .tools import find_tools


def _log(line: str) -> None:
    print(line, flush=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="studio", description="Actorsmith Studio: video -> motion -> clean -> character")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="run a project (the whole flow, or from one step)")
    r.add_argument("project", help="project folder (made if missing)")
    r.add_argument("--video", help="video for the capture step")
    r.add_argument("--motion", nargs="+", help="use these motion files instead of capturing (capture is turned off)")
    r.add_argument("--model", help="character model: rigged as it is, or rigged by AutoRig when it has no skeleton")
    r.add_argument("--no-clean", action="store_true", help="turn the clean-up step off")
    r.add_argument("--from", dest="start", choices=ORDER, help="redo from this step")
    r.add_argument("--only", choices=ORDER, help="run only this step")
    r.add_argument("--people", type=int)
    r.add_argument("--format", choices=("fbx", "glb", "bvh"))

    c = sub.add_parser("capture", help="video -> motion files (Vivo VideoMocap)")
    c.add_argument("video")
    c.add_argument("-o", "--out", required=True)
    c.add_argument("--people", type=int, default=1)
    c.add_argument("--f-mm", type=int, default=0, help="lens focal length (35 mm equivalent), if known")
    c.add_argument("--start", type=float)
    c.add_argument("--end", type=float)

    k = sub.add_parser("clean", help="clean motion files (Lissom Motion Refine)")
    k.add_argument("motions", nargs="+")
    k.add_argument("-o", "--out", required=True)
    k.add_argument("--smooth", type=float)
    k.add_argument("--no-footlock", action="store_true")
    k.add_argument("--no-despike", action="store_true")
    k.add_argument("--no-fingers", action="store_true")

    g = sub.add_parser("rig", help="rig a model (Rigsmith AutoRig)")
    g.add_argument("model")
    g.add_argument("-o", "--out", required=True)
    g.add_argument("--fingers", type=int, default=5, choices=(0, 3, 5))
    g.add_argument("--preset", default="unity", choices=("unity", "unreal", "generic"))

    t = sub.add_parser("retarget", help="put motions on a character (One Click Retarget)")
    t.add_argument("motions", nargs="+")
    t.add_argument("--character", required=True)
    t.add_argument("-o", "--out", required=True)
    t.add_argument("--format", default="fbx", choices=("fbx", "glb", "bvh"))
    t.add_argument("--ik", action="store_true")

    sub.add_parser("tools", help="show the programs found")
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a Korean console code page cannot print every character the tools do
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    tools = find_tools()
    try:
        if args.command == "tools":
            for tool in tools.values():
                print(f"{tool.label:<22} {tool.folder or '-'}\n{'':<22} python: {tool.python or '-'}"
                      + (f"   ({tool.problem()})" if tool.problem() else ""))
            return 0
        if args.command == "capture":
            made = steps.capture(tools["vivo"], args.video, args.out,
                                 {"people": args.people, "f_mm": args.f_mm, "start": args.start, "end": args.end}, _log)
        elif args.command == "clean":
            made = steps.clean(tools["lissom"], args.motions, args.out,
                               {"smooth": args.smooth, "footlock": not args.no_footlock, "despike": not args.no_despike,
                                "fingers": not args.no_fingers}, _log)
        elif args.command == "rig":
            made = steps.character(tools["autorig"], args.model, args.out,
                                   {"rig": "yes", "fingers": args.fingers, "preset": args.preset}, _log)
        elif args.command == "retarget":
            made = steps.retarget(tools["ocr"], args.motions, args.character, args.out,
                                  {"format": args.format, "ik": args.ik}, _log)
        else:
            project = Project(args.project)
            if args.video:
                project.step("capture").update(enabled=True, use="files", files=[args.video])
            if args.motion:
                project.step("capture")["enabled"] = False
                target = "clean" if not args.no_clean else "retarget"
                project.step(target).update(use="files", files=args.motion)
            if args.model:
                project.step("character").update(enabled=True, use="files", files=[args.model])
            if args.no_clean:
                project.step("clean")["enabled"] = False
            if args.people:
                project.step("capture")["settings"]["people"] = args.people
            if args.format:
                project.step("retarget")["settings"]["format"] = args.format
            project.save()
            start = args.only or args.start
            made = project.run(tools, _log, start=start, only=bool(args.only))
            if not made:
                print("[studio] everything is up to date")
                made = project.outputs("retarget")
    except steps.StepError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    for path in made:
        print(f"  -> {path}")
    return 0

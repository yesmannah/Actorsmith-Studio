# Actorsmith Studio

One window for the whole job, **video → motion → clean-up → character → retarget**, built on four programs that also
work on their own:

| Step | Program | Opens | Makes |
| --- | --- | --- | --- |
| 1. Motion from Video | Vivo VideoMocap | a video | a take: FBX, BVH and `.motion.npz` |
| 2. Clean Up | Lissom Motion Refine | a motion: FBX, BVH, GLB | the refined motion (`*_refined`) |
| 3. Character | Rigsmith AutoRig | a character model | the rigged character |
| 4. Retarget | One Click Retarget | a motion and a character | the character animated: FBX, GLB or BVH |

## The window

Pick a step on the left and its program opens on the right. It is the real program, started with its own Python and
shown inside Studio: its menus, options, viewport, timeline, shortcuts and saved settings are all there. Its file
pickers and messages open as separate windows. Closing Studio closes the programs in it.

Studio starts the program of the current step first and the others after it in the background, so going to another
step takes no time. While a program is not open, the step says so next to its name
(`Starting…`, `Closed`, `Not found`). Every program also still works on its own,
without Studio.

### My Characters and My Motions

**✔ Confirm** in the bar of Vivo VideoMocap, Lissom Motion Refine and Rigsmith AutoRig keeps the result in Studio: no
folder or format to choose. It shows under **My Characters** or **My Motions** on the left, whichever step is open. A
click opens it in the program of the current step: characters in steps 3 and 4, motions in steps 2 and 4. In step 4 a
click on a motion and a click on a character are all it takes. The program is not started again, and it asks first
when it holds a result that was not kept.

A confirmed item is a copy: it does not change when the program goes on, and confirming again makes a new one
(`name 2`). Right click renames or removes it, the **✕** removes it too (to the Recycle Bin). The files are in
`ActorsmithStudio/library`. **Export / Save Result** stay as they were, for files to use elsewhere. The programs on
their own have no Confirm button.

### Reset

**↺ Reset** in the bar of each program resets that program only: its options, the file it has open, or everything. The other
programs, confirmed items and saved files stay as they are.

### Files of the step

The left side has two groups: **Confirmed** (the two lists above) and **Files**, the files for the selected step, newest
first. In steps 2 and 4 they are found automatically: motions in Vivo VideoMocap's `outputs` folder, cleaned motions
(`_refined` in the name) there and next to motions opened in step 2, and characters in Rigsmith's output folder or the
`rigged` folder next to its model. In steps 1 and 3 they are the files opened before. *Open in ...* opens what is
selected in **Files**. The **✕** on a file (or the right-click menu) takes it off the list; the file itself stays, and *Bring Back Removed Files* in the menu shows it again. **Clear** in
the heading of a list does it for the whole list; for **My Characters** and **My Motions** it asks first and moves the items to the Recycle Bin. Drop a file on a list to add it, or drop it on
the program itself.

| Step | What the list shows |
| --- | --- |
| 1 | videos opened from this list before |
| 2 | motions in Vivo's `outputs` folder (a motion that is there as FBX is listed once, without its `.bvh` and `.motion.npz`) |
| 3 | character models opened from this list before |
| 4 | motions: `*_refined` files first, then Vivo's; characters: AutoRig's output folder |

**...** adds any other file, **↻** looks for new results. **Open in &lt;program&gt;** starts the program again with
the selected files, and asks first when it is already open, because unsaved work in it is lost. **Restart** starts it
again with no file, and asks first in the same way.

Step 4 finds a Lissom result when it was exported to Vivo's `outputs` folder, or next to a file opened from the list
of step 2 (Lissom's own suggestion). For a result saved elsewhere, drop it on the list or use **...**.

## Installing (release)

1. Download `Actorsmith-Studio-<version>-win64.zip` from the Releases page and unpack the whole folder to a short path
   you can write to, such as `D:\ActorsmithStudio` (not `Program Files`).
2. Start `Actorsmith Studio.exe`. Clean Up, Character and Retarget work at once: the four programs, Python and
   Blender 3.6 are in the folder, nothing else has to be installed.
3. **Motion from Video** needs its AI engine once: run `Setup Engine.bat` (downloads about 15 GB; NVIDIA graphics card).
   SMPL-X and MANO need a free sign-up on their own sites; put their zip files into `programs\Vivo_VideoMocap\models` and run
   it again. The AI models are licensed for **non-commercial use only**, and so is motion made with them.

Windows 10/11, 64-bit. Windows may warn about an unknown publisher at the first start, because the program is not signed.
To move to a newer version, unpack it into a new folder and copy `library` over. Confirmed motions and characters are in
`library`, takes in `programs\Vivo_VideoMocap\outputs`: deleting the folder deletes them too.

## Starting from the source

`Actorsmith Studio.exe` (Windows only; it must stay in this folder, make a shortcut to start it from elsewhere).
`Actorsmith Studio.bat` does the same without an icon. The window needs PySide6 and runs on One Click Retarget's Python
(`OneClickRetargetStandalone\.venv`); set `STUDIO_PYTHON` to use another. Each program runs on its own Python: the
`.venv` of Vivo and of One Click Retarget, Lissom's conda environment `lissom`, and for AutoRig a conda base Python
that has `pyopengltk` (`STUDIO_AUTORIG_PYTHON` sets another).

The programs are found next to the ActorsmithStudio folder. **Programs** in the window (or the environment variables
`STUDIO_VIVO`, `STUDIO_LISSOM`, `STUDIO_OCR`, `STUDIO_AUTORIG`) sets them by hand.

## Command line

The same four steps without a window, for running the whole flow in one go. It works in a project folder of its own;
the window does not use project folders.

```
python -m studio run PROJECT --video clip.mp4 --model hero.fbx       whole flow (only what changed is redone)
python -m studio run PROJECT --from clean                             redo from one step
python -m studio run PROJECT --only retarget --format glb             one step of the project

python -m studio capture  clip.mp4 -o OUT [--people 2]                any step on its own, on any files
python -m studio clean    take.motion.npz walk.fbx -o OUT
python -m studio rig      mesh.obj -o OUT
python -m studio retarget take.motion.npz --character hero.fbx -o OUT
python -m studio tools                                                which programs and Pythons were found
```

`run` redoes only what is out of date: a step is redone when its input files, their dates or its settings changed
since its last run, and so are the steps that use its results. Here motions go from step to step as `*.motion.npz`
([docs/motion_format.md](docs/motion_format.md)).

```
<project>/studio_project.json   inputs, settings and results of every step
<project>/1_capture/            <take>.motion.npz, <take>_p2.motion.npz, ...
<project>/2_clean/              the cleaned motions
<project>/3_character/          the rigged character (when AutoRig made it)
<project>/4_retarget/           <take>_RTG.fbx ...: the files to use
```

## Code

| File | What it does |
| --- | --- |
| `studio/tools.py` | finds the programs and their Pythons, and how each one is started |
| `studio/window.py` | the window: steps and their files |
| `studio/embed.py` | starts a program and shows its window inside Studio |
| `studio/launch.py` | runs a program so that its window does not flash up before it is inside Studio |
| `studio/theme.py` | Studio's look ([docs/design.md](docs/design.md)) |
| `studio/cli.py`, `project.py`, `steps.py` | the command line, project folders, running one step |
| `tools/launcher.cs`, `build_launcher.bat` | `Actorsmith Studio.exe`, which only starts the window; build it again when the icon changes |
| `tools/make_icons.py` | draws the icons of all five programs |
| `tools/make_dist.py` | builds the release: one folder with everything in it, and its zip |

## Licence

GPL-3.0 ([LICENSE](LICENSE)). The software in the release and the AI models keep their own licences: [THIRD_PARTY.md](THIRD_PARTY.md).

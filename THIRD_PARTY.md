# Third-party software

Actorsmith Studio's own code is licensed under the GNU General Public License v3.0 ([LICENSE](LICENSE)).

## The four programs (`programs\`)

| Program | Source | License |
|---|---|---|
| Vivo VideoMocap | https://github.com/yesmannah/Vivo-VideoMocap | GPL-3.0 |
| Lissom Motion Refine | https://github.com/yesmannah/lissom-motion-refine | GPL-3.0 or later |
| Rigsmith AutoRig | https://github.com/yesmannah/Rigsmith-AutoRig | GPL-3.0 |
| One Click Retarget | https://github.com/yesmannah/OneClickRetarget | MIT |

They are in the release as source code, each with its own `LICENSE` and its list of third-party software.

## AI models: not in the release, non-commercial

The release contains no AI model, weights or body model. `Setup Engine.bat` downloads GVHMR and WiLoR from their official
sources; SMPL-X and MANO are downloaded by you from their own sites. **They may only be used non-commercially, and so may
motion made with them.** The licenses are listed in `programs\Vivo_VideoMocap\THIRD_PARTY.md`.

## Blender 3.6 (`blender\`)

An unmodified copy of the official Blender 3.6 LTS build for Windows, without its debug symbols and its GPU render
kernels, run as a separate program in the background to read and write FBX and to rig characters.

- License: GNU General Public License; the texts are in `blender\license\` and `blender\copyright.txt`.
- Source code of this version: https://download.blender.org/source/ and https://projects.blender.org/blender/blender (tag `v3.6.23`).
- Blender is a trademark of the Blender Foundation. Actorsmith Studio is not made or endorsed by the Blender Foundation.

## Python and its packages (`python\`)

| Package | License |
|---|---|
| Python 3.12 (`python\qt`), Python 3.10 (`python\tk`) | PSF License |
| Qt 6 and PySide6 / shiboken6 (Qt for Python) | LGPL-3.0; source code: https://download.qt.io/official_releases/ |
| NumPy | BSD-3-Clause |
| PyOpenGL | BSD-3-Clause |
| OpenCV (opencv-python-headless, includes FFmpeg under LGPL-2.1) | Apache-2.0 |
| Tcl/Tk | Tcl/Tk License |
| MuJoCo, etils, absl-py | Apache-2.0 |
| GLFW / pyGLFW | zlib / MIT |
| Pillow | MIT-CMU (HPND) |
| typing_extensions | PSF License |
| pyopengltk | MIT |
| tkinterdnd2 (with tkdnd) | MIT / BSD-style |

The libraries are ordinary files in `python\...\site-packages` and can be replaced. Their license files are in the
`*.dist-info` folders there.

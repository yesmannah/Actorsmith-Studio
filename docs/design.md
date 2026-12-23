# Actorsmith Studio design rules

The five windows (Actorsmith Studio, Vivo VideoMocap, Lissom Motion Refine, Rigsmith AutoRig, One Click Retarget)
share their **colours**, their **buttons**, the line at the top left (icon, program name in 12 pt semibold, a short
tagline in 7 pt) and their **options panel**, which is on the left. The reference is Vivo VideoMocap.

**Letters**: Segoe UI everywhere, also in the log. 9 pt for everything, except: top bar buttons and menus 10 pt,
notes under an option 8 pt, name 12 pt, tagline 7 pt, the message in an empty viewport 11 pt. Strong text is
Segoe UI Semibold (600), never bold. The top bar's icons are `bar_icons.py`, the same file in every program.

**What stays each program's own**: its features and options, and the extra buttons only it needs.

Each program carries its own copy of the values (they are separate programs and do not import each other). When a
value changes here, change it in every theme file listed below.

## Palette

| Token | Value | Use |
| --- | --- | --- |
| window | `#151515` | gaps between panels, window background |
| panel | `#242424` | panel bodies, tool bars |
| rows | `#1a1a1a` | lists, property rows, logs (alternate row `#1e1e1e`) |
| bar | `#1c1c1c` | brand / command bar, view headers |
| header | `#2f2f2f` | category headers, list headers (hover `#383838`) |
| input | `#0f0f0f` | text fields, spin boxes, slider troughs |
| border | `#383838` | outlines of fields and panels |
| separator | `#151515` | lines between rows and panels |
| button | `#383838` | ordinary buttons (hover `#4a4a4a`) |
| hover | `#3a3a3a` | hover on flat elements |
| text | `#c8c8c8` | body text |
| bright | `#f0f0f0` | titles, brand name, values to notice |
| dim | `#808080` | hints, taglines, secondary text |
| disabled | `#5a5a5a` | disabled text |
| accent | `#0070e0` | primary action, selection, toggles that are on (hover `#1a85f0`, edge `#005bb8`) |
| viewport | `#292b30` | 3D view background (grid `#404247`, every 4th or 5th line `#54575e`) |

State colours:

| Token | Value | Meaning |
| --- | --- | --- |
| ok | `#5ec26a` | done, found, passed |
| warn | `#f0a030` | out of date, needs a look, optional thing missing |
| error | `#ff6b6b` | failed, not found |
| info | `#9cc8ff` | running, hints over a view |

## Buttons

- **Ordinary buttons**: `button` colour, lighter on hover, darker when pressed.
- **The main action** (Run Refine, Retarget, Extract Motion): filled with the accent colour.
- **Toggles** (Mesh, Bones, choices of 2 to 4): filled with the accent colour when on.
- **Corners**: as in Lissom Motion Refine: 3 px in the style sheets (Vivo, One Click Retarget, Studio); in the drawn buttons
  (Lissom, AutoRig) 3 px, and 2 px for the viewport toggles, which looks the same on screen. The outline is one screen pixel.
- A button is as wide as its text needs; the text stands in the middle.

## Top bar

One row, 42 px, on `bar`, with a 1 px `#151515` line under it, the same in all four programs:

- A brand block **345 px wide** (icon, name, tagline), so the buttons start at the same place.
- Order: **Open → main action (blue) → secondary → Stop → Save / Export → Output Folder**, then what only that
  program has (AutoRig: New, Sample, Batch; Lissom: its menus at the right end).

## Viewport

- **Header**, 34 px high, on `bar`: `3D Viewport` underlined in the accent colour, then **Mesh, Bones, Grid, Trail, Follow**, the list
  of layouts (1 to 4 views), and **Reset View** at the right end. The program's own toggles come between them.
  AutoRig's main viewport has no Trail and Follow (nothing moves there); its Test Animation window has both.
- **View name** at the bottom left of every view, `Perspective ▾`: a click changes the view. **X Y Z cross** at the
  bottom right, with one perspective view only. The axes are the program's own (Vivo and One Click Retarget: Y up,
  Lissom and AutoRig: Z up).
- **Figure**: Vivo's body in blue grey `(0.62, 0.70, 0.80)`, bones and joints `#ff941f`, fingers `#ffd140`, a soft shadow on the
  floor. Lissom shows the same body for a motion without a character (`body.py`). It reads it from the Vivo VideoMocap beside
  it, because the licence of SMPL-X forbids copying it; without Vivo, or for a skeleton whose limbs it cannot name, it shows a
  plain figure of capsules. Only Overlay has a second colour: the original in see-through orange.
- **Mouse**: left drag turns, right or middle drag moves, wheel zooms. Double click shows one of several views big and
  goes back; with one view it resets the camera. Lissom also keeps Maya's Alt + mouse.

## Playback bar

36 px high on `#1a1a1a`, the lowest thing under the viewport. The transport buttons are 40 x 26 px with 20 px icons, 8 px apart.

- Order: **first, one back, backwards, play, one on, last**, the program's own buttons, position slider, `frame / frames  seconds`, speed (0.1x to 2x),
  **Loop**. The button of the direction that is playing shows pause. The icons are drawn as shapes (`transport_icon`).
- Keys: ← / → one frame, Home / End. Space plays, except in Lissom (Space: one view big, as in Maya; play: Alt+V).
- AutoRig's main window has no bar, because nothing moves there; its Test Animation window has it.
- The program's own: Reference Pose (One Click Retarget), Frame Settings, Go to Largest Change, the timeline with foot
  contacts and the range slider above the bar (Lissom), In / Out (AutoRig's Test Animation window).

## Options panel

500 px wide at the start in all four programs; its right edge can be dragged. 4 px gaps between the panels. As the Details
panel of Unreal Engine:

- **Categories**: a header bar (`header` colour, semibold, ▼ / ▶) that folds the rows under it.
- **Rows**: `name | value` on `#242424` (hover `#2a2a2a`), at least 28 px high, the name 22 px from the edge and 170 px wide, a
  `#1b1b1b` line under each row. A hint stands under the value in `dim`.
- **Headers** (categories, Takes, Animations, Progress, Log): 28 px with a 1 px `#151515` line at the bottom. A button in one
  (Clear, Delete, Add Files...) is about 20 px high, 8 px from the right edge, never touching the edge of the header.
- **Fields**: `#0f0f0f` with a 1 px `#383838` border, corners 3 px. **Scroll bars**: 10 px on `#151515`, a round handle
  `#575757` with 1 px around it (hover `#808080`), no arrows. The Tk programs draw both with `bar_icons.box`.
- **Check boxes**: 15 px, corners 3 px, accent colour when on. **Sliders**: dark groove, light round handle.

## Progress

The same in all four programs, right above the log, 90 px high: a header `Progress` with the percentage at the right, up to
two lines saying what is going on, and an 8 px bar. It says **Ready** when nothing is running; done, running and failed use
the state colours. No program has another status bar.

## Log

The same in all four programs, 200 px high, at the bottom of the left panel: a category header `Log` that folds it, with a small
**Clear** button; Segoe UI 9 pt, as the Progress text, on `#1a1a1a`; every line starts with its time (`[10:09:14]`, `#5a5a5a`); long lines
wrap, no sideways scrolling; warnings and errors in the state colours.

## Theme files

| Program | File |
| --- | --- |
| Vivo VideoMocap | `Vivo_VideoMocap/vivo_mocap/theme.py` (reference) |
| One Click Retarget | `OneClickRetargetStandalone/oneclickretarget/theme.py` (same colours and buttons as Vivo) |
| Actorsmith Studio | `ActorsmithStudio/studio/theme.py` (copy of Vivo's) |
| Lissom Motion Refine | `mocap_refine/theme.py`; the panel is `build_panel` in `gui.py` (Tkinter) |
| Rigsmith AutoRig | `THEME` at the top of `AutoRig/autorig.py` (Tkinter) |

## Known differences

Left as they are, because they are set in the programs' window code and not in a theme:

- Lissom's timeline and 3D view: some bluish greys, and its own orange and blue for the labels and trails of original and refined.
- AutoRig's layouts: joints are edited and weights painted in the main view only; the other views show the result.

## 아이콘

`tools/make_icons.py`가 다섯 아이콘을 한 세트로 그린다 (`python tools/make_icons.py --install`이면 각 프로그램 자리로 복사).

- 공통: 모서리 둥근 타일, 왼쪽 위가 밝은 대각선 그라데이션과 위쪽 광택, 흰 그림(같은 선 굵기, 둥근 끝), 그림 아래 옅은 그림자.
- 프로그램마다 타일 색과 그림만 다르다.

| 프로그램 | 색 | 그림 |
|---|---|---|
| Actorsmith Studio | 파랑 | 단계를 잇는 흐름 곡선 끝의 재생 버튼 |
| Vivo VideoMocap | 청록 | 비디오 카메라 안의 사람 |
| Lissom Motion Refine | 보라 | 떨리는 선이 부드러운 곡선으로 |
| Rigsmith AutoRig | 주황 | 관절 고리가 있는 뼈대 |
| One Click Retarget | 초록 | 작은 골격에서 큰 캐릭터로 넘어가는 화살표 |

모든 창의 창 아이콘과 왼쪽 위 로고로 쓰인다 (로고는 26px, AutoRig만 22px).

Lissom과 One Click Retarget의 `tools/make_icon.py`는 예전 아이콘을 그린다. 실행하면 새 아이콘을 덮어쓰니 쓰지 않는다.

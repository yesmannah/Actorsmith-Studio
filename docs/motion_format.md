# Actorsmith Studio: shared motion format and coordinate conventions

All Actorsmith Studio tools hand motion to each other as one file format, so that a clip never has to go
through FBX (and a Blender round trip) between two steps. FBX / BVH / glTF stay the formats for the outside
world: engines, DCC tools, people.

## The motion file (`*.motion.npz`)

One clip of one skeleton, a numpy `.npz`:

| Key | Shape | Meaning |
|---|---|---|
| `names` | `[J]` str | joint names, every parent before its children |
| `parents` | `[J]` int | parent index, `-1` for the root |
| `rest` | `[J, 4, 4]` | rest matrices in **armature space** |
| `pose` | `[F, J, 4, 4]` | posed matrices in armature space, one set per frame |
| `obj` | `[F, 4, 4]` | armature space → world space, per frame |
| `fps` | float | frames per second |
| `frame_start` | int, optional | number of the first frame (default 0) |
| `contact_sides`, `contact` | optional | foot contacts written by Lissom: `contact[i]` is a `[F]` bool mask for side `contact_sides[i]` (`L` / `R`) |

Any other key is kept as it is by tools that do not know it.

**World space is Z-up, in metres** (Blender's convention). The armature space can be anything; `obj` says how it sits
in the world. A tool whose own space is Y-up keeps it as the armature space and writes the fixed turn into `obj`:

```
Y-up → Z-up:  [[1, 0, 0, 0],
               [0, 0,-1, 0],
               [0, 1, 0, 0],
               [0, 0, 0, 1]]
```

Matrices may contain scale (Lissom keeps it); a reader that wants pure rotations orthonormalises them.

Reference code: `Vivo_VideoMocap/pipeline/motion_format.py` (write, and SMPL-X ↔ motion), and
`mocap_refine/motion_entry.py` (read, validate, refine).

## Who reads and writes it

| Tool | Writes | Reads |
|---|---|---|
| Vivo VideoMocap | `<take>.motion.npz` with every export (52 joints: SMPL-X body + fingers, same world as the 3D view) | – (it hands the motion to Lissom in memory) |
| Lissom Motion Refine | `refine.py motion.npz out.npz` → refined `.npz` (+ `_report.json`); `--dump` from any file | `refine.py motion.npz ...`, without Blender |
| One Click Retarget | – (planned: source / output motion) | – (planned) |
| Rigsmith AutoRig | – | – (planned: test animations) |

Vivo runs Lissom in-process: `pipeline/stage_refine.py` turns the SMPL-X result into this format, runs Lissom's
`core.pipeline.run`, and turns the result back into SMPL-X parameters (round-trip error 0.000 mm).

## Coordinate conventions per tool

Each tool keeps its own convention inside; conversion happens only at the edges.

| Tool | Up | Forward | Units | Notes |
|---|---|---|---|---|
| Motion file | +Z (world) | – | m | armature space free, given by `obj` |
| Vivo VideoMocap (SMPL-X, GVHMR) | +Y | +Z (after the scene step) | m | BVH / FBX exported in cm, Y-up |
| Lissom Motion Refine | +Z | – | file units, thresholds relative to leg length | reads FBX/BVH/glTF through Blender, `.npz` directly |
| One Click Retarget | +Y | +Z | file units | Z-up files are stood up when read |
| Rigsmith AutoRig | Blender (+Z) inside, FBX / GLB on export | – | m | Mixamo / Unity Humanoid bone names |

## Skeleton names

Joint names are matched by the tools' own detection (Lissom `core/feet.py` and `core/hands.py`, One Click Retarget's
characterizer). The SMPL family's names (`pelvis`, `left_hip`, `left_ankle`, `left_foot` = toes, `left_index1` …)
and Mixamo names (`Hips`, `LeftUpLeg`, `LeftFoot`, `LeftToeBase`, `LeftHandIndex1` …) are both recognised.

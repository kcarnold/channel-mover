# DSP-identical X32 channel remapper — plan

## Context

The current `channel_mover.py` does ~70% of the job for both channels and buses. Three things are missing:

1. **A precise, enforced invariant.** The tool currently produces output even when the remap would change the DSP (broken pairs, lost pan, wrong tap format, orphaned references). The goal is the opposite: *only allow remaps that produce bit-identical audio output*. Anything else must fail loudly.
2. **Coverage of every reference site.** Notable misses: dyn keysrc (`/ch/XX/dyn` 13th field), output families per-family, FX source strings (later, in the bus phase).
3. **Ground truth.** `config-data-ref.txt` is partially wrong / contradictory. Test expectations must be grounded in `.scn` files produced by X32-Edit, not by trusting the doc.

The user has X32-Edit (no hardware). UI/Streamlit work is deferred.

### Scope split: channels first, buses later

- **This plan covers the channels phase only.** Bus remapping has a substantially harder legal class (tap-point inheritance on unlinked pairs, bus refs in outputs/fx, bus-to-matrix sends) and would roughly double the validator and fixture surface. Channels-only is the 80/20 — most users either rebuild bus structure at sound check anyway, or can wait.
- **Buses are deferred to a separate Phase 2 plan**, including the tap-point inheritance experiment that gates the expanded "unlinked-singleton" legal class.

### Decisions

- **Legal class: strict pair-preserving only.** Singleton moves, odd/even swaps, and parity flips are refused.
- **Fixtures: two-direct-setup.** Both `before.scn` and `after.scn` are built by 1–3 *direct clicks* on a default scene in X32-Edit — no GUI remap, no drag-moves. The two scenes are independently constructed at their respective desired states. `steps.md` (and `after-steps.md`) list the clicks.

---

## The hard invariant: DSP-identical or refuse

A remapping is **legal** iff loading the rewritten scene on an X32 produces bit-identical audio to loading the original. The tool validates the proposed crossbar against the input scene up front. If outside the legal class, it prints exactly which violation occurred and exits non-zero. Nothing gets rewritten.

### Why a stricter class is required (the pair-separation problem)

X32 mix-send lines use an **asymmetric pair format**:
- Odd YY in `/ch/XX/mix/YY` carries 5 fields: `on level pan type panFollow`.
- Even YY carries 2 fields: `on level`.

Pan/type/panFollow on the odd member governs the *pair* — meaningfully when linked, stored-but-ignored when unlinked (for pan). The `type` field's behavior on unlinked pairs (does the even member inherit?) is exactly what Phase 2 has to validate before relaxing the legal class.

Concrete failure modes a naive permutation hits:

| Move | What changes |
|---|---|
| Linked pair (1,2) → unlinked-style destination | bus 1's pan was steering stereo placement; on the destination the pan field is ignored. Audio changes. |
| Unlinked source → linked destination | Pan field that was meaningless now controls L/R balance. Audio changes. |
| Within-pair swap (1↔2) | Odd-member pan moves to even slot; "left" and "right" sides of any stereo signal swap. Audio changes. |
| Singleton move (just ch5→ch9, leaving ch6) | Pair structure broken. Stored pan/EQ that were odd-member values now sit in an even slot of a different pair. Audio changes. |

### Legal class (channels)

Let `σ` be the proposed permutation on channel indices. X32 fixes pair structure as `(1,2), (3,4), …`. The remap is legal iff **both** hold:

1. **`σ` is pair-preserving with consistent orientation**: for every k, `σ(2k-1) = 2·σ̂(k)-1` and `σ(2k) = 2·σ̂(k)`, where `σ̂` is the induced channel-pair permutation on {1..16}. (No singleton moves, no odd↔even swaps.)
2. **All references resolve**: every channel index appearing as a *value* (gate keysrc, dyn keysrc, output source code, channel mix-send path) on a line of the input scene maps to an index in σ's domain.

When the input is legal, the rewritten scene is DSP-identical *by construction*:
- Mix-send line format depends only on parity, parity is preserved → lines never need to be reformatted.
- `/config/chlink` is reordered as a permutation of pairs → link state travels with its pair.
- Pan/type/panFollow on the odd member stays on the odd member of the destination pair → semantics preserved whether linked or unlinked.
- Conv-1 / conv-2 source codes are re-encoded with the new channel indices → references still point at the same audio source.

If the user wants a non-pair-preserving move, they do it manually in X32-Edit. The tool refuses; it does not "best-effort" rewrite.

### Validation pass (runs first, no side effects)

A future `validate.py` produces a list of structured errors before any rewriting:

- `NonPairPreservingChannelMap{from: int, to: int, reason: "pair partner maps elsewhere"|"parity flipped"}`
- `UnmappedReference{path: str, line_no: int, kind: "gate_keysrc"|"dyn_keysrc"|"output_src", value: int|str}`
- `IncompleteCrossbar{kind: "channel", missing: list[int]}`
- `BusRemapAttempted{...}` — channels-only phase: refuse if `mapping.json` contains a non-identity bus crossbar, with a pointer to the Phase 2 plan.

A clean `validate()` is a precondition for `remap()`; the CLI prints all errors and exits 2.

---

## X32-Edit-driven fixture methodology

Every behavioral claim is grounded in an X32-Edit-produced `.scn` file checked into the repo.

### Fixture build protocol (per scenario)

For each scenario S the repo carries, under `tests/fixtures/<S>/`:

- `before.scn` — built in X32-Edit by following `steps.md` from a **default new scene**.
- `after.scn` — also built in X32-Edit, by following `after-steps.md` from a **default new scene**, with channels placed *directly at their post-remap positions*. No GUI remap. No drag-moves.
- `mapping.json` — the crossbar the user would apply to go from `before` to `after`.
- `steps.md`, `after-steps.md` — exact click-by-click X32-Edit instructions, so anyone (the user or a reviewer) can regenerate either file in under 60 seconds.

The roundtrip test loads `before.scn`, runs the remapper with `mapping.json`, and asserts the result equals `after.scn` after a documented normalization step (whitespace within value-list fields, line ordering inside same path-prefix). The normalization is itself fixture-validated: a `before.scn → parse → serialize` round-trip must equal `before.scn` after the same normalization, for every fixture.

### Channel-only scenarios (sequenced; one PR each)

Each is one PR-sized chunk: build the fixtures in X32-Edit, commit them, make the test pass.

| # | Name | Purpose | What's in `before.scn` (clicks from default) | Crossbar |
|---|---|---|---|---|
| F0 | identity | parser round-trip baseline | default new scene, save | identity |
| F1 | named-channel-rename | scribble strip / icon / color preserved | rename ch1 → "Kick", set color | swap pair (1,2)↔(3,4) |
| F2 | simple-pair-swap | pair as a unit | rename ch1 "A", ch3 "B" (unlinked) | swap pair (1,2)↔(3,4) |
| F3 | linked-pair-move | link bit follows pair | link pair (1,2), rename ch1 "A" | swap pair (1,2)↔(3,4) |
| F6 | output-routed-from-channel | output src updates (channel side) | route OUT 1 ← ch 5 | swap pair (5,6)↔(9,10), expect `/outputs/main/01` src code remapped |
| F8 | gate-sidechain | sidechain ref follows source | ch1 gate keyed from ch5 | swap pair (5,6)↔(7,8); expect `/ch/01/gate` 8th field updated |
| F9 | dyn-keysrc-channel | NEW coverage | ch1 dyn keyed from ch5 | same; expect `/ch/01/dyn` 13th field updated |
| F13 | dca-grp | DCA bitmap travels with channel | ch1 in DCA 1, ch5 in DCA 2 | swap pair (1,2)↔(5,6) |
| F14 | mute-grp | mute-group bitmap travels with channel | similar | same |
| F16 | scribble-everything | gauntlet | composite of F1–F14 | composite |
| **Illegal (validator-only)** | | | | |
| X1 | reject-singleton | refuses ch5→ch9 alone | F8 input | non-pair-preserving channel map |
| X2 | reject-within-pair-swap | refuses ch1↔ch2 | F1 input | within-pair odd/even swap |
| X3 | reject-unmapped-ref | refuses if crossbar drops a referenced source | F8 input minus ch5 in crossbar | unmapped sidechain target |
| X4 | reject-bus-crossbar | refuses any non-identity bus crossbar in this phase | F0 input | mapping.json with bus moves |

Bus-side fixtures move to the Phase 2 plan.

### Doc-validation experiments (channels-only subset)

| Claim under test | Experiment | What we learn |
|---|---|---|
| Conv-1 codes 1..32 reference channel strips (current code) vs "In01..In32" (doc:244) | Build a scene where ch1 has aggressive EQ and ch2 gates from ch1; check whether the keysrc value reads ch1's *processed* signal. Save and inspect the integer. | Whether conv-1 1..32 references pre- or post-strip, and the stored integer offset. |
| Tap default fill on default empty scene | Capture default new scene with no edits. | The "empty" baseline every other fixture diffs against. (This is F0.) |
| chlink semantics for non-adjacent attempts | Try to link ch1 with ch3 in the GUI. | Confirms pair structure (1,2)(3,4)… is hard-wired. |
| `/outputs/{main,rec}/NN` first value = conv-2 code for channels | Route OUT 1 ← ch 5, export, read value. | Confirm/correct conv-2 table for channel codes 26..57. |
| Which output families can be sourced from a channel? | Try sourcing each of `/outputs/{main,aux,p16,aes,rec}` from ch 5. | Which families need conv-2 channel-code remap. |

Bus-side experiments (panFollow, FX source format, `/ch/XX/mix/YY` even-YY format, `/bus/XX/grp/dca` bitmap, **tap-point inheritance on unlinked pairs**) move to Phase 2.

---

## Module layout (target end state — channels phase)

```
channel_mover/                  # package replaces channel_mover.py in phase P9
  __init__.py
  conventions.py    # conv-1, conv-2: encode/decode against Reference type
  references.py     # declarative table of every channel reference site
  scene.py          # ConfigLine, parse_line, parse_scene, serialize_scene, normalize
  links.py          # ChannelLink reordering for /config/chlink
  crossbar.py       # Crossbar; is_pair_preserving()
  validate.py       # legal-class validator; structured errors
  remap.py          # Remapper: assumes validated crossbar
  cli.py            # `python -m channel_mover remap in.scn -o out.scn --map mapping.json`
streamlit_app.py    # unchanged; not part of this plan
tests/
  fixtures/F0,F1,F2,F3,F6,F8,F9,F13,F14,F16/{before,after,mapping,steps,after-steps}.{scn,json,md}
  fixtures/illegal/X1..X4/...
  fixtures/doc-claims/<claim>/{README.md, evidence.scn}
  test_fixture_roundtrip.py   # P1 — parse → serialize identity round-trip
  test_conventions.py         # P3
  test_validate.py            # P2
  test_remap_<F#>.py          # P4..P7
  test_crossbar.py            # P2
```

Until P9, the package is the existing `channel_mover.py` module file; new helpers added in early phases (e.g. `serialize_scene`) live in that file and migrate to `scene.py` in P9.

## What gets remapped (channels-only table)

| Category | Path pattern | What's remapped | Codec |
|---|---|---|---|
| Channel index in path | `/ch/{XX}/...` | `XX` | channel pair-permutation |
| Channel input source | `/ch/{XX}/config` 4th value field | source code | conv-1 (channel range) |
| Gate sidechain | `/ch/{XX}/gate` 8th value field | source code | conv-1 (channel range) |
| Dyn keysrc — channel | `/ch/{XX}/dyn` 13th value field | source code | conv-1 (channel range) — NEW |
| Output src — main/aux/p16/aes/rec | `/outputs/{family}/{NN}` 1st value | source code | conv-2 (channel range only — bus codes refuse) |
| Channel→bus send path | `/ch/{XX}/mix/{YY}/...` | `XX` only (YY untouched in channels phase) | channel permutation |
| Channel link array | `/config/chlink` | reorder 16-bit array by pair permutation | — |

Bus-touching rows (bus path remap, buslink, auxin/fxrtn→bus send, bus→matrix send, fx source MIXn parsing, dyn keysrc on `/bus`) deferred to Phase 2.

### What is explicitly NOT remapped (passthrough; tests assert verbatim)

- All `/bus/...`, `/main/...`, `/mtx/...`, `/auxin/...`, `/fxrtn/...`, `/fx/...` paths (channels phase)
- `/-stat/...`, `/-show/...`
- `/config/userrout/in|out`, `/config/routing/...` — physical IO routing
- `/headamp/...`, `/-ha/...`, `/-insert/...`
- `/config/buslink`, `/config/auxlink`, `/config/fxlink`, `/config/mtxlink` — left untouched (no bus remap)
- DCA / mute group assignment bitmaps — these store membership; remap by *moving with the strip* via the path-segment remap, not by editing the bitmap. F13/F14 lock this in.

---

## Roadmap

Each phase = one PR. Each leaves a green test suite.

**P1 — F0 fixture + parse/serialize round-trip.** Capture F0 (default scene) in X32-Edit, add `serialize_scene`, add `test_fixture_roundtrip.py` that asserts parse → serialize is the identity (after a minimal documented normalization). *This is the foundation: without lossless parse↔serialize, no later fixture comparison is trustworthy.*

**P2 — crossbar legality.** Add `Crossbar.is_pair_preserving()`, `validate.py`, fixtures X1–X4. Tests assert exact `ValidationError` shapes. X-fixtures need only `mapping.json` against an existing fixture's `before.scn`.

**P3 — conv-1 channel-range experiment + codec.** Run the conv-1 doc-claim experiment, commit the evidence scene, build the channel half of `conventions.py`. Round-trip every observed code.

**P4 — fixtures F1, F2, F3 (path/link).** Pure path-remap and `/config/chlink` reorder. First end-to-end remap PR.

**P5 — fixture F8 (gate sidechain) and F9 (dyn keysrc).** Reference-field remap for in-channel value fields. Adds `references.py` entries.

**P6 — fixture F6 (output from channel) + conv-2 channel-range experiment.** Per-family output src remap.

**P7 — fixtures F13, F14 (DCA / mute group bitmap travel-with-strip).**

**P8 — fixture F16 (composite gauntlet) + CLI.** Wire `python -m channel_mover remap`. Replace the legacy `TestCrossbarRoundtrip` (`test_channel_mover.py:521`) with one that uses only pair-preserving permutations.

**P9 — legacy module refactor.** Move salvageable pieces from `channel_mover.py` into the new package as re-exports; delete `SceneGenerator` / `SourceCodeMapper` paths now that fixtures cover them. Streamlit app keeps working through the same `Crossbar` JSON format.

## Phase 2 (separate plan)

Buses. Includes:
- Bus path remap, `/config/buslink`, bus-to-matrix sends, auxin/fxrtn→bus sends.
- Bus refs in outputs (conv-2 bus range) and FX source strings (`MIXn` format).
- **Tap-point inheritance experiment**: does the even member of an unlinked bus pair inherit the odd member's `type` field at runtime? Answer gates the expanded legal class (allow unlinked-singleton bus moves iff "no, even ignores odd's type when unlinked").
- Fixtures F4, F5, F7, F10, F11, F12, F15.
- Bus DCA/mute bitmap fixtures.

---

## Out of scope (channels phase, and beyond unless explicitly added)

- All bus work — see Phase 2 plan.
- UI rewrite (Streamlit/Pyodide/TS port).
- Non-pair-preserving "best effort" remaps. If the user wants one, they do it in X32-Edit.
- Matrix index remapping.
- Mass renames / scribble-strip mutation.
- FX source string parsing (Phase 2 — needs `MIXn` format experiment).

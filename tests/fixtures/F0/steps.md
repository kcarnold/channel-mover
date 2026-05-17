# F0 — identity baseline

**Purpose:** establish the parser-round-trip baseline. F0's `before.scn` is a
default new X32 scene with no edits. Every other fixture's `before.scn` is one
of these plus a small, recorded set of clicks.

## Producing `before.scn`

1. Open X32-Edit, **offline** (Setup → "Offline" mode).
2. File → **New Scene** (accept the default name; do not rename).
3. File → **Save Scene As...** → save the file as
   `tests/fixtures/F0/before.scn` (UTF-8 text, default extension `.scn`).
4. No other clicks. Do not touch the GUI between steps 2 and 3.

That's the entire protocol. The whole point of F0 is "what does X32-Edit
emit when nothing has been edited?" — the file is the answer, and it
serves as the empty baseline that every later fixture's diff is measured
against.

## Verification

Once `before.scn` is committed, run:

```
pytest tests/test_fixture_roundtrip.py -q
```

The `F0` parametrization must pass. If it fails, the failure tells us the
parser or serializer is lossy on the simplest possible input — the
foundational bug to fix before any remap work can be trusted.

## Notes

- `mapping.json`, `after.scn`, and `after-steps.md` do not exist for F0.
  The identity remap has nothing to do, so there is no remap test here —
  F0 only feeds the round-trip test.
- This protocol assumes X32-Edit version 4.x (file header `#4.0#`). If
  your X32-Edit emits a different header version, capture it anyway and
  open an issue noting the version — the fixtures may need versioning.

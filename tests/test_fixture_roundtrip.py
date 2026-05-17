"""Parse-then-serialize must be lossless on real X32-Edit-produced scenes.

This is the foundation the rest of the channel-remapper test plan depends on:
without a lossless parse↔serialize, no fixture-based remap comparison can
distinguish parser bugs from remap bugs.

Run via:  pytest tests/test_fixture_roundtrip.py -q
"""
from pathlib import Path

import pytest

from channel_mover import SceneParser, normalize_for_roundtrip, serialize_scene

FIXTURE_ROOT = Path(__file__).parent / "fixtures"


def _discover_fixtures():
    """All `tests/fixtures/F*/before.scn` files that exist today."""
    if not FIXTURE_ROOT.exists():
        return []
    return sorted(FIXTURE_ROOT.glob("F*/before.scn"))


def _parametrize_fixtures():
    found = _discover_fixtures()
    if not found:
        return [
            pytest.param(
                None,
                id="no-fixtures-yet",
                marks=pytest.mark.skip(
                    reason=(
                        "No F-fixtures captured yet. "
                        "See tests/fixtures/F0/steps.md to produce the first one."
                    )
                ),
            )
        ]
    return [pytest.param(path, id=path.parent.name) for path in found]


@pytest.mark.parametrize("fixture_path", _parametrize_fixtures())
def test_fixture_parse_serialize_is_identity(fixture_path):
    """`before.scn` → parse → serialize must equal the original (after normalization)."""
    original = fixture_path.read_text()

    parser = SceneParser()
    parser.parse_scene_file(original)
    reconstructed = serialize_scene(parser)

    assert normalize_for_roundtrip(reconstructed) == normalize_for_roundtrip(original), (
        f"Parse → serialize round-trip changed content of {fixture_path}. "
        "The parser or serializer is lossy on this scene; later fixture-based "
        "remap tests will not be trustworthy until this is fixed."
    )

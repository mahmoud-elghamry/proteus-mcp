"""Offline synthetic unit tests for Proteus 8.6 (FILEVER 814 / CDB v5 / $MKRBUSNODE) support."""
import struct

import pytest

from proteus_mcp.engine import proteus_paths
from proteus_mcp.engine.component_codec import _entities
from proteus_mcp.engine.pin_geometry import _glyph_tip
from proteus_mcp.engine.proteus_project import UnsupportedFormat, _cdb_entity_table_offset


def _synthetic_cdb_with_bridge(version: int, bridge: bytes) -> bytes:
    """Build a minimal one-sheet CDB with 1 entity and the requested header version & bridge."""
    header = struct.pack("<4I", version, 1, 1, 0) + b"\x04ROOT"
    # Pad up to offset 50 where the length-prefixed sheet title starts
    header = header.ljust(50, b"\x00")
    title = b"\x00"  # empty sheet title
    post_title = b"\x00" * 29
    entity_count = struct.pack("<I", 1)
    # Minimal entity record: index=1, kind=2, zero=0, object_id=1, ref="U1", 1 pin ("AD[0..15]", "16"), a=0, prop_idx=1, b=0xFFFFFFFF
    entity = (
        struct.pack("<4I", 1, 2, 0, 1)
        + b"\x02U1"
        + struct.pack("<I", 1)
        + b"\x09AD[0..15]"
        + b"\x0216"
        + struct.pack("<3I", 0, 1, 0xFFFFFFFF)
    )
    return header + title + post_title + entity_count + entity + bridge


def _synthetic_pin_glyph_dsn(glyph_name: str, marker_name: str, tip_xy: tuple[int, int]) -> bytes:
    """Build a minimal synthetic DSN prefix containing a single pin glyph with origin + node marker."""
    def _marker_rec(name: str, xy: tuple[int, int]) -> bytes:
        raw = name.encode("ascii") + b"\x00"
        size = max(40, 28 + len(raw))
        rec = bytearray(size)
        struct.pack_into("<I", rec, 0, size)
        rec[8:10] = b"\x06\x02"
        struct.pack_into("<iiI", rec, 16, xy[0], xy[1], 0)
        rec[28:28 + len(raw)] = raw
        return bytes(rec)

    records = _marker_rec("$MKRORIGIN", (0, 0)) + _marker_rec(marker_name, tip_xy)
    body = struct.pack("<3I", 12 + len(records), 2, 1) + records
    name_bytes = glyph_name.encode("ascii")
    return bytes([len(name_bytes)]) + name_bytes + b"\x00\x00\x00\x00" + body + b"ISIS CIRCUIT FILE\x1a\x00"


@pytest.mark.parametrize("version,bridge", [
    (5, struct.pack("<3I", 1, 1, 1)),
    (7, bytes.fromhex("0100000001000000000001000000")),
    (3, struct.pack("<3I", 1, 1, 1)),
])
def test_cdb_v3_v5_v7_entity_table_and_bridge(version, bridge):
    cdb = _synthetic_cdb_with_bridge(version, bridge)
    offset = _cdb_entity_table_offset(cdb)
    assert offset == 80
    records, parsed_bridge = _entities(cdb)
    assert parsed_bridge == bridge
    assert "U1" in records
    assert records["U1"]["pins"] == [("AD[0..15]", "16")]


def test_cdb_unknown_bridge_still_rejected():
    cdb = _synthetic_cdb_with_bridge(5, b"\x99" * 14)
    with pytest.raises(UnsupportedFormat, match="Unknown entity/property table bridge"):
        _entities(cdb)


@pytest.mark.parametrize("marker", ["$MKRNODE", "$MKRBUSNODE"])
def test_glyph_tip_accepts_node_and_bus_node_markers(marker):
    dsn = _synthetic_pin_glyph_dsn("$PINBUS", marker, (254000, 0))
    assert _glyph_tip(dsn, "$PINBUS") == (254000, 0)


def test_proteus_paths_data_falls_back_to_root_library(tmp_path, monkeypatch):
    # Portable/8.6-style install where LIBRARY/ sits directly under PROTEUS_HOME
    (tmp_path / "BIN").mkdir()
    (tmp_path / "BIN" / "PDS.EXE").write_bytes(b"")
    (tmp_path / "LIBRARY").mkdir()
    monkeypatch.setenv("PROTEUS_HOME", str(tmp_path))
    monkeypatch.delenv("PROTEUS_DATA", raising=False)
    assert proteus_paths.data() == tmp_path

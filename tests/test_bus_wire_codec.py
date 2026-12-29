"""Offline synthetic unit tests for native BUS WIRE encoding/decoding and mixed bus/wire junction trees."""
import pytest

from proteus_mcp.engine.net_objects import read_wire
from proteus_mcp.engine.proteus_project import UnsupportedFormat
from proteus_mcp.engine.wire_codec import _junction_records, wire_record


def test_wire_record_and_read_wire_plain_vs_bus_roundtrip():
    pts = [(0, 0), (508000, 0)]

    plain_raw = wire_record(pts, bus=False)
    plain = read_wire(plain_raw, 0)
    assert plain["bus"] is False
    assert plain["points"] == pts
    assert plain["labels"] == []
    assert plain["end"] == len(plain_raw)

    bus_raw = wire_record(pts, labels=[{"text": "AD[0..15]", "position": (254000, -240000)}], bus=True)
    bus = read_wire(bus_raw, 0)
    assert bus["bus"] is True
    assert bus["points"] == pts
    assert len(bus["labels"]) == 1
    assert bus["labels"][0]["text"] == "AD[0..15]"
    assert bus["end"] == len(bus_raw)


def test_read_wire_rejects_unknown_header():
    with pytest.raises(UnsupportedFormat, match="Not a plain native wire or bus wire"):
        read_wire(b"\x02\x99" + b"\x00" * 40, 0)


def test_junction_records_mix_bus_backbone_with_normal_tap_branches():
    bus_pin = ("U1", "AD[0..15]")
    t1 = ("@TERMINAL_T1", "PIN")
    t2 = ("@TERMINAL_T2", "PIN")
    endpoints = [
        {"key": bus_pin, "location": (0, 0), "direction": (1, 0)},
        {"key": t1, "location": (508000, 508000), "direction": (0, -1)},
        {"key": t2, "location": (762000, 508000), "direction": (0, -1)},
    ]
    j0, j1 = (508000, 0), (762000, 0)
    paths = {
        bus_pin: [(0, 0), j0],
        t1: [(508000, 508000), j0],
        t2: [(762000, 508000), j1],
    }
    links = [{"first": j0, "second": j1, "points": [j0, j1], "bus": True}]
    labels_by_pin = {bus_pin: [{"text": "AD[0..15]", "position": (254000, -200000)}]}

    built = _junction_records(
        endpoints, [], [j0, j1], paths, links, labels_by_pin, preserve_geometry=True, bus_pins={bus_pin}
    )
    decoded = [read_wire(w["record"], 0) for w in built["wires"]]
    bus_segs = [d for d in decoded if d["bus"]]
    tap_segs = [d for d in decoded if not d["bus"]]

    assert len(bus_segs) == 2  # pin->j0 backbone + j0->j1 bus bridge
    assert len(tap_segs) == 2  # t1->j0 and t2->j1 normal green tap wires
    assert any(lbl["text"] == "AD[0..15]" for seg in bus_segs for lbl in seg["labels"])

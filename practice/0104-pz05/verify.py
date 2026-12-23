"""Compare native results with mini-scada for integer registers, equal quality."""
from ctypes import CDLL, c_int
from pathlib import Path

from src.core.deadband import DeadbandFilter
from src.core.models import Tag

lib = CDLL(str(Path(__file__).with_name("libgate.so").resolve()))
changed = lib.changed
changed.argtypes = [c_int, c_int, c_int]
changed.restype = c_int

for current, previous, threshold in [
    (90, 10, 50), (90, 10, 80), (90, 10, 81), (10, 90, 80),
    (0, 0, 0), (0, 0, 1), (65535, 0, 65535), (0, 65535, 65535),
]:
    gate = DeadbandFilter(threshold)
    gate.mark_stored(Tag("T", previous, quality="GOOD"))
    expected = gate.would_store(Tag("T", current, quality="GOOD"))
    actual = changed(current, previous, threshold)
    print(current, previous, threshold, actual, expected)
    if actual != expected:
        raise SystemExit("native decision differs from DeadbandFilter")

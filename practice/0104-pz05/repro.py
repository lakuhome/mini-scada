"""Run from the repository root with PYTHONPATH=."""
import sys

from src.core.deadband import DeadbandFilter
from src.core.models import Tag

try:
    gate = DeadbandFilter(float(sys.argv[1]))
except ValueError as exc:
    print("Rejected:", exc)
    sys.exit(0)

for value in (10, 90):
    sample = Tag("T", value, quality="GOOD")
    print(value, gate.should_store(sample))

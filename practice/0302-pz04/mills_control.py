"""Seed one Deadband fault per temporary copy and run a fixed test suite."""

from pathlib import Path
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[2]
TARGET = Path("src/core/deadband.py")
BASE_TESTS = Path("src/tests/test_deadband.py")
EXTRA_TEST = """from src.core.deadband import DeadbandFilter
from src.core.models import Quality, Tag


def test_bad_quality_transition_equal_value():
    filter_ = DeadbandFilter(0.5)
    assert filter_.should_store(Tag("TEMP", 20.0, 0, Quality.GOOD))
    assert filter_.should_store(Tag("TEMP", 20.0, 1, Quality.BAD))
"""
CASES = {
    "D1": ((">= self.threshold", "> self.threshold"),),
    "D2": (("abs(tag.value - last_value)", "(tag.value - last_value)"),),
    "D3": (("if last_state is None:\n            return True",
            "if last_state is None:\n            return False"),),
    "D4": (("get(tag.id)", "get('shared')"), ("[tag.id]", "['shared']")),
    "D5": (("        if tag.quality != last_quality:\n            return True\n", ""),),
}


def run(directory, label, source):
    (directory / TARGET).write_text(source, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider",
         str(BASE_TESTS), "test_quality_transition.py"],
        cwd=directory, encoding="utf-8", capture_output=True,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    print(f"\n=== {label} ===\n{result.stdout.rstrip()}", flush=True)
    if result.stderr:
        print(result.stderr.rstrip(), flush=True)
    if result.returncode not in (0, 1):
        raise RuntimeError(f"{label}: pytest exit {result.returncode}")
    return result


def main():
    baseline = (ROOT / TARGET).read_text(encoding="utf-8")
    with TemporaryDirectory(prefix="mini-scada-mills-") as path:
        directory = Path(path)
        (directory / "src/core").mkdir(parents=True)
        (directory / BASE_TESTS.parent).mkdir()
        shutil.copyfile(ROOT / "src/core/models.py", directory / "src/core/models.py")
        shutil.copyfile(ROOT / BASE_TESTS, directory / BASE_TESTS)
        (directory / "test_quality_transition.py").write_text(EXTRA_TEST, encoding="utf-8")
        clean = run(directory, "baseline", baseline)
        if clean.returncode:
            raise RuntimeError("Baseline requires classification before seeding")
        detected = 0
        for label, changes in CASES.items():
            mutated = baseline
            for old, new in changes:
                if mutated.count(old) != 1:
                    raise RuntimeError(f"{label}: source no longer matches baseline")
                mutated = mutated.replace(old, new, 1)
            result = run(directory, label, mutated)
            detected += int(result.returncode == 1)
        print(f"\nM={len(CASES)} m={detected} n=0 (observed in the baseline suite)")


if __name__ == "__main__":
    main()

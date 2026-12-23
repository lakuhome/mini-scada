import json
from pathlib import Path

import pytest

from gate import BASE, MS, NEW, evaluate, regression

HERE = Path(__file__).parent / "results"


@pytest.mark.parametrize(("extra", "verdict"), [
    (5*MS, "PASS"), (5*MS+1, "RECHECK"), (-MS, "PASS"),
])
def test_threshold(extra, verdict):
    assert regression([200*MS]*5, [200*MS + extra]*5) == verdict


def test_noise():
    assert regression([200*MS]*5, [200*MS]*4 + [206*MS]) == "REPEAT"


def test_reproduction():
    assert evaluate(HERE) == json.loads((HERE / "gate.json").read_text())


@pytest.mark.parametrize("defect", ["attempt", "memory", "valid", "delay_ms"])
def test_non_comparable(tmp_path, defect):
    for version in (BASE, NEW):
        name = f"{version}-load.json"
        data = json.loads((HERE / name).read_text())
        if version == NEW:
            if defect == "attempt":
                data["rows"].pop()
            elif defect == "memory":
                data["memory"] = "max"
            else:
                data["rows"][2][defect] = 0
        (tmp_path / name).write_text(json.dumps(data))
    with pytest.raises(ValueError):
        evaluate(tmp_path)

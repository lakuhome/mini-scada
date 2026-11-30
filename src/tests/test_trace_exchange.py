import importlib.util
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest


MODULE = Path(__file__).resolve().parents[2] / "practice/0104-pz03-polling/trace_exchange.py"
spec = importlib.util.spec_from_file_location("trace_exchange", MODULE)
trace_exchange = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trace_exchange)


@pytest.mark.parametrize("escalate", [False, True])
def test_start_cleans_up_tracer_when_child_pid_is_unavailable(tmp_path, monkeypatch, escalate):
    tracer = Mock(pid=12345)
    if escalate:
        tracer.wait.side_effect = [subprocess.TimeoutExpired("strace", 5), 0]
    kill_group = Mock()
    monkeypatch.setattr(trace_exchange, "OUT", tmp_path)
    monkeypatch.setattr(trace_exchange.subprocess, "Popen", Mock(return_value=tracer))
    monkeypatch.setattr(trace_exchange, "wait_for", Mock(side_effect=RuntimeError("no child")))
    monkeypatch.setattr(trace_exchange.os, "killpg", kill_group, raising=False)
    monkeypatch.setattr(trace_exchange.signal, "SIGKILL", 9, raising=False)

    with pytest.raises(RuntimeError, match="no child"):
        trace_exchange.start("poller", "src.da.polling_engine")

    assert kill_group.call_count == (2 if escalate else 1)
    assert tracer.wait.call_count == (2 if escalate else 1)
    assert "poller" not in trace_exchange.active

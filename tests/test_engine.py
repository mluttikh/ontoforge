"""The checks engine: one implementation of the checks (editor/checks.js), run from Python with Node."""

import shutil
from pathlib import Path

import pytest

from termloom import engine
from termloom.config import load_config
from termloom.project import load_project

DEMO = Path(__file__).parents[1] / "examples" / "acme-logistics"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")


def test_a_file_the_engine_cannot_read_is_passed_as_termloom_writes_it(monkeypatch):
    project = load_project(load_config(DEMO))
    calls = []
    real = engine.run

    def run(payload):
        calls.append({k: dict(v) if isinstance(v, dict) else v for k, v in payload.items()})
        out = real(payload)
        if len(calls) == 1:  # as if the engine's parser couldn't read this file
            out["unreadable"] = ["vocab/shipping/pallet.ttl"]
        return out

    monkeypatch.setattr(engine, "run", run)
    issues = engine.analyze(project)["issues"]
    assert len(calls) == 2
    first, second = calls[0]["files"]["vocab/shipping/pallet.ttl"], calls[1]["files"]["vocab/shipping/pallet.ttl"]
    assert "Pallet" in second and second.startswith("@prefix")
    assert first == second  # the demo is formatted by termloom, so the rewrite is the same text
    assert engine.analyze(project)["issues"] == issues  # kept with the project: no third run


def test_without_node_the_error_says_what_to_install(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(engine.EngineError, match="needs Node.js"):
        engine.node()

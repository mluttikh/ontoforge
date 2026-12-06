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


def test_the_editor_finds_what_validate_finds(tmp_path):
    """The Workspace runs the engine in the browser on settings.json and snapshot.json: it must find the same
    problems as validate's engine run (the demo, with a few problems added)."""
    import json
    import subprocess

    from termloom.editing import settings, snapshot

    root = tmp_path / "demo"
    shutil.copytree(DEMO, root, ignore=shutil.ignore_patterns("site", ".git"))
    (root / "vocab/shipping/oops.ttl").write_text(
        "@prefix acme: <https://example.org/acme/def/> .\n@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n\n"
        "acme:oops a skos:Concept ;\n    skos:inScheme acme:shipping ;\n    skos:prefLabel \"Pallet\"@en ;\n"
        "    skos:broader acme:nothing-here .\n", encoding="utf-8")
    config = load_config(root)
    project = load_project(config)
    from termloom.editing import LocalEditor
    from termloom.pipeline import readiness

    expected = engine.analyze(project)
    payload = {"settings": settings(config, "local"), "snapshot": snapshot(config), "questions": LocalEditor(config).questions()}
    script = Path(__file__).parent / "js" / "workspace_parity.mjs"
    r = subprocess.run(["node", str(script)], input=json.dumps(payload), capture_output=True, text=True, check=True)
    found = json.loads(r.stdout)
    assert found["issues"] == expected["issues"]
    assert any(i["rule"] == "unknown-broader" for i in expected["issues"])
    python = {m: r.to_dict() for m, r in readiness(project).items()}
    for m, r in python.items():  # the editor adds nextLabel and ready to the engine's {stage, next, checks}
        assert found["readiness"][m]["checks"] == r["checks"], m
        assert found["readiness"][m]["next"] == r["next"]
    assert payload["questions"], "the demo has competency questions"

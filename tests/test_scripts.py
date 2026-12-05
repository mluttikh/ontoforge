import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sus_scores():
    sus = load("sus").sus
    assert sus([5, 1] * 5) == 100
    assert sus([1, 5] * 5) == 0
    assert sus([3] * 10) == 50
    with pytest.raises(ValueError):
        sus([3] * 9)


def test_sus_report(tmp_path, capsys):
    f = tmp_path / "r.csv"
    f.write_text("participant,role,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10\nA,expert,5,1,5,1,5,1,5,1,5,1\nB,modeller,3,3,3,3,3,3,3,3,3,3\n")
    assert load("sus").main(str(f)) == 0
    out = capsys.readouterr().out
    assert "expert" in out and "100.0" in out and "all" in out and " 75.0" in out

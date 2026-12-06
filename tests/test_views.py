"""Saved views: files in views/ that the editor writes and the local editor checks (views.py)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from termloom.editing import EditError, LocalEditor, snapshot
from termloom.views import ViewError, canonical, check, is_view_path

ROOT = Path(__file__).parents[1]


def test_a_view_file_is_checked():
    assert check('{"title": "Drafts", "filters": {"status": ["draft"]}, "query": ""}')["title"] == "Drafts"
    for bad, why in [("[]", "not a view"), ('{"title": ""}', "needs a title"), ('{"title": "x", "sort": 1}', "unknown key"),
                     ('{"title": "x", "filters": {"colour": ["red"]}}', "unknown facet"),
                     ('{"title": "x", "filters": {"status": "draft"}}', "must be a list"), ("{", "not JSON")]:
        with pytest.raises(ViewError, match=why):
            check(bad)
    assert is_view_path("views/drafts-2.json")
    assert not any(map(is_view_path, ["views/../x.json", "views/a/b.json", "views/Drafts.json", "other/x.json"]))


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_the_editor_writes_views_as_termloom_does():
    view = {"title": "Réception & co", "filters": {"module": ["shipping"], "definition": ["missing"]}, "query": "pal"}
    script = ("import('./src/termloom/editor/facets.js').then(m => process.stdout.write(m.viewText("
              + json.dumps(view) + ")))")
    r = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True)
    assert r.stdout == canonical(check(r.stdout))


def test_the_local_editor_saves_views_and_only_good_ones(config):
    editor = LocalEditor(config)
    good = canonical({"title": "Drafts", "filters": {"status": ["draft"]}, "query": ""})
    editor.write("views/drafts.json", good, None)
    assert (config.root / "views/drafts.json").read_text() == good
    assert snapshot(config)["views"] == {"views/drafts.json": good}
    with pytest.raises(EditError, match="can't be saved"):
        editor.write("views/bad.json", '{"title": ""}\n', None)
    with pytest.raises(EditError, match="differently"):
        editor.write("views/ugly.json", '{"title":"Drafts"}', None)
    with pytest.raises(EditError, match="Not a term"):
        editor.write("views/../ontology.json", good, None)

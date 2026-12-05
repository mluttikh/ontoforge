import pytest

from fake_github import FakeGitHub
from termloom.github_api import GitHubAPI, upsert_comment
from termloom.pages import PagesError, update_pages_api
from termloom.project import load_project
from termloom.triage import apply_triage, triage


@pytest.fixture
def gh():
    return FakeGitHub()


@pytest.fixture
def api(gh):
    return GitHubAPI(gh.api, "token", gh.repo, gh)


def site(tmp_path, name, files):
    d = tmp_path / name
    for rel, data in files.items():
        f = d / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data if isinstance(data, bytes) else data.encode())
    return d


def test_publishes_without_force_and_keeps_previews(gh, api, tmp_path):
    assert update_pages_api(api, site(tmp_path, "a", {"index.html": "A", "old.html": "x", "img.png": b"\x89PNG\xff"}))
    assert gh.files() == {"index.html": b"A", "old.html": b"x", "img.png": b"\x89PNG\xff", ".nojekyll": b""}
    first = gh.refs["heads/gh-pages"]

    assert update_pages_api(api, site(tmp_path, "p", {"index.html": "P", "c/x.html": "x"}), "preview/pr-3")
    assert update_pages_api(api, site(tmp_path, "b", {"index.html": "B"}))
    assert gh.files() == {"index.html": b"B", ".nojekyll": b"", "preview/pr-3/index.html": b"P", "preview/pr-3/c/x.html": b"x"}
    assert not update_pages_api(api, site(tmp_path, "b2", {"index.html": "B"}))  # nothing changed

    assert update_pages_api(api, None, "preview/pr-3")
    assert gh.files() == {"index.html": b"B", ".nojekyll": b""}
    # Linear history: every commit builds on the previous one.
    head, chain = gh.refs["heads/gh-pages"], []
    while head:
        chain.append(head)
        parents = gh.commits[head]["parents"]
        head = parents[0] if parents else None
    assert len(chain) == 4 and chain[-1] == first


def test_only_changed_files_are_sent(gh, api, tmp_path):
    files = {f"c/t{i}.html": f"term {i}" for i in range(250)}
    update_pages_api(api, site(tmp_path, "a", files))
    assert sum(1 for m, r in gh.calls if r == "git/trees" and m == "POST") == 3  # batches of 100
    gh.calls.clear()
    files["c/t7.html"] = "changed"
    update_pages_api(api, site(tmp_path, "b", files))
    assert sum(1 for m, r in gh.calls if r == "git/trees" and m == "POST") == 1


def test_retries_after_a_concurrent_publish(gh, api, tmp_path):
    update_pages_api(api, site(tmp_path, "a", {"index.html": "A"}))
    gh.before_ref_update = lambda: update_pages_api(api, site(tmp_path, "o", {"index.html": "O"}), "preview/pr-9")
    assert update_pages_api(api, site(tmp_path, "p", {"index.html": "P"}), "preview/pr-3")
    assert {"preview/pr-9/index.html", "preview/pr-3/index.html"} <= set(gh.files())


def test_explains_a_blocking_ruleset(gh, api, tmp_path):
    update_pages_api(api, site(tmp_path, "a", {"index.html": "A"}))
    gh.block_ref_updates = True
    with pytest.raises(PagesError, match="ruleset"):
        update_pages_api(api, site(tmp_path, "b", {"index.html": "B"}))


def test_refuses_to_remove_everything(api):
    with pytest.raises(PagesError):
        update_pages_api(api, None, "")


def test_comment_is_created_once_then_updated(gh, api):
    assert upsert_comment(api, 5, "preview", "first") == "created"
    assert upsert_comment(api, 5, "checks", "summary") == "created"
    assert upsert_comment(api, 5, "preview", "second") == "updated"
    bodies = [c["body"] for c in gh.comments[5]]
    assert bodies == ["<!-- termloom:preview -->\nsecond", "<!-- termloom:checks -->\nsummary"]


def test_triage_applies_labels_assignee_and_comment(gh, api, config):
    result = triage(load_project(config), "### Term\n\nhttps://example.org/test/truck")
    apply_triage(api, 12, result)
    apply_triage(api, 13, result)  # the label exists by now
    assert gh.issue_labels[12] == {"module:fleet"} and gh.assignees[12] == {"fleet-owner"}
    assert "Truck" in gh.comments[12][0]["body"]
    assert "module:fleet" in gh.labels


def test_from_env_uses_the_workflow_settings(monkeypatch, config):
    monkeypatch.setenv("GITHUB_API_URL", "https://ghes.example/api/v3")
    monkeypatch.setenv("GITHUB_REPOSITORY", "org/vocab")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    api = GitHubAPI.from_env(config)
    assert (api.api_url, api.repo) == ("https://ghes.example/api/v3", "org/vocab")
    monkeypatch.delenv("GITHUB_API_URL")
    monkeypatch.delenv("GITHUB_REPOSITORY")
    config.github.host = "octocorp.ghe.com"
    assert GitHubAPI.from_env(config).api_url == "https://api.octocorp.ghe.com"

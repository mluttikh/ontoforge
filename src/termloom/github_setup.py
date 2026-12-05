"""``termloom setup-github``: one-time repository setup using the GitHub CLI (gh)."""

from __future__ import annotations

import json
import shutil
import subprocess

from .config import Config

LABELS = {
    "feedback": ("0E8A16", "Feedback from the website"),
    "comment": ("C5DEF5", "Comment or question about a term"),
    "change": ("FBCA04", "Suggested change to a term"),
    "new-term": ("1D76DB", "Proposed new term"),
}


def _gh(*args: str, data: dict | None = None) -> subprocess.CompletedProcess:
    if data is not None:
        args = (*args, "--input", "-")
    return subprocess.run(["gh", *args], capture_output=True, text=True,
                          input=json.dumps(data) if data is not None else None)


PAGES_SOURCE = {"build_type": "legacy", "source": {"branch": "gh-pages", "path": "/"}}


def _setup_pages(repo: str) -> str:
    """Serve GitHub Pages from the gh-pages branch (the official site plus pull-request previews)."""
    if _gh("api", f"repos/{repo}/branches/gh-pages").returncode != 0:
        tree = _gh("api", "-X", "POST", f"repos/{repo}/git/trees", "--jq", ".sha",
                   data={"tree": [{"path": ".nojekyll", "mode": "100644", "type": "blob", "content": ""}]})
        commit = _gh("api", "-X", "POST", f"repos/{repo}/git/commits", "--jq", ".sha",
                     data={"message": "Start the gh-pages branch", "tree": tree.stdout.strip(), "parents": []})
        ref = _gh("api", "-X", "POST", f"repos/{repo}/git/refs",
                  data={"ref": "refs/heads/gh-pages", "sha": commit.stdout.strip()})
        if ref.returncode != 0:
            return f"could not create the gh-pages branch ({(ref.stderr or tree.stderr or commit.stderr).strip()})"
    exists = _gh("api", f"repos/{repo}/pages").returncode == 0
    r = _gh("api", "-X", "PUT" if exists else "POST", f"repos/{repo}/pages", data=PAGES_SOURCE)
    if r.returncode != 0:
        return f"could not configure ({(r.stderr or r.stdout).strip()})"
    return "serving the gh-pages branch (the official site, plus previews under /preview/)"


def setup_github(config: Config, pages: bool = True) -> list[str]:
    """Create feedback labels (and module labels) and enable GitHub Pages. Returns a log."""
    if not shutil.which("gh"):
        raise RuntimeError("The GitHub CLI 'gh' is not installed. See https://cli.github.com/")
    repo = config.github.repo
    if not config.github.enabled:
        raise RuntimeError("Set github.repo (owner/name) in ontology.yaml first.")
    log = []
    labels = dict(LABELS)
    for m in config.modules:
        labels[f"module:{m.id}"] = ("BFD4F2", f"Feedback about the {m.title} module")
    for name, (color, description) in labels.items():
        r = _gh("label", "create", name, "--repo", repo, "--color", color, "--description", description, "--force")
        log.append(f"label {name}: {'ok' if r.returncode == 0 else r.stderr.strip()}")
    if pages:
        log.append(f"GitHub Pages: {_setup_pages(repo)}")
    return log

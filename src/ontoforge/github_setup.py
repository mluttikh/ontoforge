"""``ontoforge setup-github``: one-time repository setup using the GitHub CLI (gh)."""

from __future__ import annotations

import shutil
import subprocess

from .config import Config

LABELS = {
    "feedback": ("0E8A16", "Feedback from the website"),
    "comment": ("C5DEF5", "Comment or question about a term"),
    "change": ("FBCA04", "Suggested change to a term"),
    "new-term": ("1D76DB", "Proposed new term"),
}


def _gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True)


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
        r = _gh("api", "-X", "POST", f"repos/{repo}/pages", "-f", "build_type=workflow")
        if r.returncode == 0:
            log.append("GitHub Pages: enabled (source: GitHub Actions)")
        elif "already" in (r.stdout + r.stderr).lower() or "409" in r.stderr:
            log.append("GitHub Pages: already enabled")
        else:
            log.append(f"GitHub Pages: could not enable ({r.stderr.strip() or r.stdout.strip()})")
    return log

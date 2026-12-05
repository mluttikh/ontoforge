"""Publish the website to the gh-pages branch: the official site at the root and previews of
pull requests under preview/pr-<number>/, without the two overwriting each other.

Every publish replaces the branch with a single fresh commit (no history, so the branch stays
small) and pushes with --force-with-lease, so a concurrent publish is never lost: the push that
loses the race fetches the new state and tries again.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import Config

BRANCH = "gh-pages"
PREVIEW_DIR = "preview"
BOT = ["-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]


class PagesError(RuntimeError):
    pass


def public_url(config: Config) -> str:
    """Address of the published site: site.url, or the GitHub Pages address of github.repo."""
    if config.site_url:
        return config.site_url.rstrip("/") + "/"
    if config.github.enabled:
        owner, name = config.github.repo.split("/", 1)
        host = f"{owner.lower()}.github.io"
        return f"https://{host}/" if name.lower() == host else f"https://{host}/{name}/"
    return ""


def preview_path(number: str | int) -> str:
    return f"{PREVIEW_DIR}/pr-{number}"


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise PagesError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def _remote_head(repo: Path, remote: str) -> str:
    """Current commit of the remote gh-pages branch, or "" if it doesn't exist yet."""
    r = _git(repo, "ls-remote", "--heads", remote, BRANCH)
    return r.stdout.split()[0] if r.stdout.strip() else ""


def _apply(tree: Path, site: Path | None, path: str) -> None:
    if path:
        target = tree / path
        if target.exists():
            shutil.rmtree(target)
        if site is not None:
            shutil.copytree(site, target)
    else:
        # Replace the official site, keep the previews.
        for child in tree.iterdir():
            if child.name in (".git", PREVIEW_DIR):
                continue
            shutil.rmtree(child) if child.is_dir() else child.unlink()
        for child in site.iterdir():
            dest = tree / child.name
            shutil.copytree(child, dest) if child.is_dir() else shutil.copy2(child, dest)
    (tree / ".nojekyll").touch()  # serve files as they are, without Jekyll


def update_pages(repo: Path, site: Path | None, path: str = "", message: str = "Publish website",
                 remote: str = "origin", attempts: int = 5) -> bool:
    """Put `site` at `path` on the gh-pages branch (path "" = the official site at the root; site
    None = remove `path`). Returns False if nothing changed. The repository's own working tree,
    index and branches are not touched."""
    path = path.strip("/")
    if site is None and path in ("", PREVIEW_DIR):
        raise PagesError("Refusing to remove the whole website.")
    for attempt in range(1, attempts + 1):
        head = _remote_head(repo, remote)
        with tempfile.TemporaryDirectory(prefix="termloom-pages-") as tmp:
            tree = Path(tmp) / "tree"
            tree.mkdir()
            env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index"), "GIT_WORK_TREE": str(tree)}

            def git(*args: str) -> str:
                r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env)
                if r.returncode != 0:
                    raise PagesError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
                return r.stdout.strip()

            if head:
                _git(repo, "fetch", "--quiet", "--depth", "1", remote, f"+refs/heads/{BRANCH}:refs/termloom/pages")
                git("read-tree", "refs/termloom/pages")
                git("checkout-index", "--all", "--force")
            _apply(tree, site, path)
            git("add", "--all", "--force", ".")
            new_tree = git("write-tree")
            if head and new_tree == git("rev-parse", "refs/termloom/pages^{tree}"):
                return False
            commit = git(*BOT, "commit-tree", new_tree, "-m", message)
            pushed = _git(repo, "push", "--quiet", f"--force-with-lease=refs/heads/{BRANCH}:{head}", remote,
                          f"{commit}:refs/heads/{BRANCH}", check=False)
            if pushed.returncode == 0:
                return True
            if attempt == attempts:
                raise PagesError(f"Could not push to {BRANCH}: {pushed.stderr.strip()}")
    return False

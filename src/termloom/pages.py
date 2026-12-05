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
    """Address of the published site: site.url or, on github.com, the usual GitHub Pages address.

    Elsewhere (Enterprise Server, ghe.com, or privately published sites, which get a random
    address) the address can't be guessed: `termloom setup-github` stores it in site.url."""
    if config.site_url:
        return config.site_url.rstrip("/") + "/"
    if config.github.enabled and config.github.hostname == "github.com":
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


# -- publishing through the GitHub API ----------------------------------------------------------
# Commits created through the API with the workflow's token are signed by GitHub, and the branch
# only moves forward (no force push). This satisfies the rulesets companies commonly apply to all
# branches: "block force pushes", "require signed commits" and "require linear history".

BATCH_FILES = 100
BATCH_BYTES = 4_000_000


def _blob_sha(data: bytes) -> str:
    import hashlib

    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _local_files(site: Path, prefix: str) -> dict[str, bytes]:
    files = {}
    for f in sorted(site.rglob("*")):
        if f.is_file():
            rel = f.relative_to(site).as_posix()
            files[f"{prefix}/{rel}" if prefix else rel] = f.read_bytes()
    return files


def update_pages_api(api, site: Path | None, path: str = "", message: str = "Publish website",
                     attempts: int = 5) -> bool:
    """Same as update_pages, but through the GitHub REST API (see above)."""
    from .github_api import GitHubError

    path = path.strip("/")
    if site is None and path in ("", PREVIEW_DIR):
        raise PagesError("Refusing to remove the whole website.")
    ref = f"heads/{BRANCH}"
    for attempt in range(1, attempts + 1):
        try:
            head = api.request("GET", f"git/ref/{ref}")["object"]["sha"]
        except GitHubError as e:
            if e.status != 404:
                raise
            head = ""
        current: dict[str, str] = {}  # path -> blob sha
        base_tree = None
        if head:
            base_tree = api.request("GET", f"git/commits/{head}")["tree"]["sha"]
            tree = api.request("GET", f"git/trees/{base_tree}?recursive=1")
            if tree.get("truncated"):
                raise PagesError("The gh-pages branch is too large to update through the API.")
            current = {e["path"]: e["sha"] for e in tree["tree"] if e["type"] == "blob"}

        # The wanted state of the branch.
        def inside(p: str, folder: str) -> bool:
            return p == folder or p.startswith(folder + "/")

        if path:
            keep = {p: s for p, s in current.items() if not inside(p, path)}
            new = _local_files(site, path) if site is not None else {}
        else:
            keep = {p: s for p, s in current.items() if inside(p, PREVIEW_DIR)}
            new = _local_files(site, "")
        new.setdefault(".nojekyll", b"")

        changes = []  # tree entries: added or changed files with content, removed files with sha None
        for p, data in new.items():
            if current.get(p) != _blob_sha(data):
                changes.append((p, data))
        removed = [p for p in current if p not in keep and p not in new]
        if not changes and not removed:
            return False

        entries = []
        for p, data in changes:
            try:
                entries.append({"path": p, "mode": "100644", "type": "blob", "content": data.decode("utf-8")})
            except UnicodeDecodeError:  # binary file: upload it as a blob first
                import base64

                blob = api.request("POST", "git/blobs", {"content": base64.b64encode(data).decode(), "encoding": "base64"})
                entries.append({"path": p, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        entries += [{"path": p, "mode": "100644", "type": "blob", "sha": None} for p in removed]

        tree_sha = base_tree
        batch, size = [], 0
        for i, entry in enumerate(entries):
            batch.append(entry)
            size += len(entry.get("content") or "")
            if len(batch) >= BATCH_FILES or size >= BATCH_BYTES or i == len(entries) - 1:
                payload = {"tree": batch}
                if tree_sha:
                    payload["base_tree"] = tree_sha
                tree_sha = api.request("POST", "git/trees", payload)["sha"]
                batch, size = [], 0
        commit = api.request("POST", "git/commits",
                             {"message": message, "tree": tree_sha, "parents": [head] if head else []})["sha"]
        try:
            if head:
                api.request("PATCH", f"git/refs/{ref}", {"sha": commit, "force": False})
            else:
                api.request("POST", "git/refs", {"ref": f"refs/{ref}", "sha": commit})
            return True
        except GitHubError as e:
            # 422: someone else updated the branch meanwhile (not a fast-forward); try again.
            # Anything else, e.g. a ruleset that blocks the update, is reported.
            if e.status != 422 or attempt == attempts:
                raise PagesError(f"Could not update {BRANCH}: {e}. If a ruleset protects all branches, "
                                 f"exclude {BRANCH} from it or set site.publishing to 'actions'.") from e
    return False

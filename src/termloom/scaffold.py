"""``termloom init``: create a new ontology repository from templates."""

from __future__ import annotations

from pathlib import Path

TEMPLATE_DIR = Path(__file__).parent / "templates" / "project"
RENAMES = {"_github": ".github", "gitignore": ".gitignore", "pre-commit-config.yaml": ".pre-commit-config.yaml"}
DEFAULT_SPEC = "termloom @ git+https://github.com/mluttikh/termloom"


def _target_name(rel: Path) -> Path:
    return Path(*[RENAMES.get(part, part) for part in rel.parts])


def init_project(
    target: Path,
    title: str,
    base_iri: str,
    prefix: str,
    repo: str = "",
    description: str = "",
    tool_spec: str = DEFAULT_SPEC,
    force: bool = False,
) -> list[Path]:
    if not base_iri.endswith(("/", "#")):
        base_iri += "/"
    if (target / "ontology.yaml").exists() and not force:
        raise FileExistsError(f"{target / 'ontology.yaml'} already exists (use --force to overwrite templates)")
    owner, _, name = (repo or "").partition("/")
    slug = "".join(ch if ch.isalnum() else "-" for ch in (name or prefix).lower()).strip("-") or "vocabulary"
    values = {
        "__TITLE__": title,
        "__DESCRIPTION__": description or f"Shared vocabulary for {title}.",
        "__BASE_IRI__": base_iri,
        "__PREFIX__": prefix,
        "__REPO__": repo or "your-org/your-repo",
        "__TERMLOOM_SPEC__": tool_spec,
        "__SLUG__": slug,
        "__ORIGINS__": f"https://{owner.lower()}.github.io" if owner and name else "",
    }
    written = []
    for src in sorted(TEMPLATE_DIR.rglob("*")):
        if src.is_dir() or src.name == ".DS_Store":
            continue
        dest = target / _target_name(src.relative_to(TEMPLATE_DIR))
        if dest.exists() and not force:
            continue
        text = src.read_text(encoding="utf-8")
        for key, value in values.items():
            text = text.replace(key, value)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        written.append(dest)
    (target / "vocab").mkdir(exist_ok=True)
    return written

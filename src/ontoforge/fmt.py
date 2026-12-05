"""Format Turtle files canonically (``ontoforge fmt``)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .project import iter_ttl_files
from .turtle import file_prefixes, parse_turtle, serialize


@dataclass
class FormatResult:
    path: Path
    changed: bool
    error: str = ""


def prefixes_for(config: Config, graph) -> dict[str, str]:
    prefixes = config.all_prefixes()
    for p, ns in file_prefixes(graph).items():
        if p not in prefixes and ns not in prefixes.values():
            prefixes[p] = ns
    return prefixes


def format_text(config: Config, text: str) -> str:
    graph = parse_turtle(text)
    return serialize(graph, prefixes_for(config, graph), config.languages)


def format_files(config: Config, paths: list[Path] | None = None, check: bool = False) -> list[FormatResult]:
    results = []
    for path in paths or iter_ttl_files(config.root):
        original = path.read_text(encoding="utf-8")
        try:
            formatted = format_text(config, original)
        except Exception as exc:
            results.append(FormatResult(path, False, str(exc).strip().splitlines()[0]))
            continue
        changed = formatted != original
        if changed and not check:
            path.write_text(formatted, encoding="utf-8")
        results.append(FormatResult(path, changed))
    return results

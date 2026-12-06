"""Saved views: a filter of the editor's table (which kinds, modules, statuses, problems, ...), saved as a
small JSON file in the project's ``views/`` folder, so everyone working on the project has it and its
changes are reviewed like any other. The editor writes them; this module checks them.

A view file, ``views/<name>.json``::

    {
      "title": "Shipping terms without a definition",
      "filters": {"module": ["shipping"], "definition": ["missing"]},
      "query": ""
    }

``filters`` maps a facet (see FACETS) to the values to show; ``query`` is text to find. termloom writes
them with two-space indents, keys in this order, and a newline at the end.
"""

from __future__ import annotations

import json
import re

from .config import Config

VIEWS_DIR = "views"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\.json")
# The facets of the editor's table (facets.js FACETS); a view may only filter on these.
FACETS = ("kind", "module", "status", "severity", "rule", "definition", "place", "feedback", "changed", "language")
KEYS = ("title", "description", "filters", "query")


class ViewError(ValueError):
    pass


def is_view_path(rel: str) -> bool:
    parts = rel.split("/")
    return len(parts) == 2 and parts[0] == VIEWS_DIR and bool(NAME.fullmatch(parts[1]))


def canonical(view: dict) -> str:
    """A view as termloom writes it (as the editor's JSON.stringify(view, null, 2) does)."""
    return json.dumps({k: view[k] for k in KEYS if k in view}, indent=2, ensure_ascii=False) + "\n"


def check(text: str) -> dict:
    """The view in a view file, or a ViewError that says what is wrong with it."""
    try:
        view = json.loads(text)
    except json.JSONDecodeError as e:
        raise ViewError(f"not JSON: {e.msg} (line {e.lineno})") from e
    if not isinstance(view, dict):
        raise ViewError("not a view: expected an object with a title and filters")
    unknown = sorted(set(view) - set(KEYS))
    if unknown:
        raise ViewError(f"unknown key(s): {', '.join(unknown)}")
    title = view.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 120:
        raise ViewError("needs a title (at most 120 characters)")
    for k in ("description", "query"):
        if k in view and (not isinstance(view[k], str) or len(view[k]) > 1000):
            raise ViewError(f"{k} must be text")
    filters = view.get("filters", {})
    if not isinstance(filters, dict):
        raise ViewError("filters must be an object of facets and their values")
    for facet, values in filters.items():
        if facet not in FACETS:
            raise ViewError(f"unknown facet '{facet}'; the facets are: {', '.join(FACETS)}")
        if not isinstance(values, list) or not all(isinstance(v, str) and len(v) <= 200 for v in values):
            raise ViewError(f"the values of '{facet}' must be a list of text")
    return view


def read_views(config: Config) -> dict[str, str]:
    """The project's view files: {views/<name>.json: text}."""
    folder = config.root / VIEWS_DIR
    if not folder.is_dir():
        return {}
    return {f"{VIEWS_DIR}/{p.name}": p.read_text(encoding="utf-8") for p in sorted(folder.iterdir())
            if p.is_file() and NAME.fullmatch(p.name)}

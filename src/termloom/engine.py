"""The checks engine. The checks of terms, classes, properties and individuals, and what a module still
needs for its next stage, have one implementation: in JavaScript (editor/checks.js), so that the editor
in the browser finds exactly what `termloom validate`, the website build and CI find. This module runs it
with Node.js.

The engine reads the Turtle that `termloom fmt` writes. A file that rdflib can read but the engine can't
(Turtle written by other tools) is passed to it as termloom writes it, so the checks see the same data.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .project import LoadedProject, is_shape_file

ENGINE = Path(__file__).parent / "editor" / "engine.mjs"
NODE_MAJOR = 20


class EngineError(RuntimeError):
    pass


def node() -> str:
    """The Node.js program, or an EngineError that says how to get it."""
    exe = shutil.which("node")
    if exe is None:
        raise EngineError(f"termloom needs Node.js (version {NODE_MAJOR} or later) for its checks, and can't find "
                          "it. Install it from https://nodejs.org (or with your package manager), then try again.")
    return exe


def run(payload: dict) -> dict:
    result = subprocess.run([node(), str(ENGINE)], input=json.dumps(payload, ensure_ascii=False), capture_output=True, check=False,
                            text=True, encoding="utf-8")
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines()
        raise EngineError("The checks engine failed: " + (next((x for x in reversed(lines) if x.strip()), "") or
                                                          f"exit code {result.returncode}"))
    return json.loads(result.stdout)


def settings(config) -> dict:
    """What the engine needs to know about the project (a part of the editor's settings.json)."""
    from .config import STAGES
    from .ontology import DATATYPE_NAMES

    return {
        "baseIri": config.base_iri,
        "ontologyNs": config.ontology_ns,
        "individualsNs": config.individuals_ns,
        "languages": config.languages,
        "defaultLanguage": config.default_language,
        "prefixes": config.all_prefixes(),
        "modules": [{"id": m.id, "title": m.title, "path": m.path, "steward": m.steward, "stage": m.stage}
                    for m in config.modules],
        "stages": list(STAGES),
        "external": [{"prefix": e.prefix, "namespace": e.namespace, "title": e.title} for e in config.external],
        "datatypeNames": {str(k): v for k, v in DATATYPE_NAMES.items()},
    }


def analyze(project: LoadedProject, questions: dict | None = None) -> dict:
    """{issues, readiness} for a loaded project, from the engine (kept with the project). `questions`: the
    results of the competency questions (pipeline.run_questions), run if not given."""
    if project.engine_results is not None and questions is None:
        return project.engine_results
    from .pipeline import run_questions
    from .turtle import serialize

    cfg = project.config
    root = cfg.root.resolve()

    def rel(path: Path) -> str:
        try:
            return path.resolve().relative_to(root).as_posix()
        except ValueError:
            return str(path)

    if questions is None:
        questions = run_questions(project)
    files, others, by_rel = {}, [], {}
    for path, text in project.texts.items():
        if is_shape_file(cfg, path):
            others.append(rel(path))
        else:
            files[rel(path)] = text
            by_rel[rel(path)] = project.files[path]
    external = {rel(p): t for p, t in project.external_texts.items()}
    payload = {
        "settings": settings(cfg),
        "files": files,
        "external": external,
        "paths": others + [rel(e.path) for e in project.errors],
        "prefixes": project.prefixes,
        "questions": {m: [{"status": r.status, "data": bool(r.data)} for r in rs] for m, rs in questions.items()},
    }
    out = run(payload)
    if out["unreadable"]:
        ext_graphs = {}
        for p in project.external_texts:
            from .turtle import parse_turtle

            ext_graphs[rel(p)] = lambda p=p: parse_turtle(project.external_texts[p], str(p))
        for path in out["unreadable"]:
            if path in files:
                files[path] = serialize(by_rel[path], project.prefixes, cfg.languages)
            elif path in external:
                external[path] = serialize(ext_graphs[path](), project.prefixes, cfg.languages)
        out = run(payload)
    project.engine_results = out
    return out

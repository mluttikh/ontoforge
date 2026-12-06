"""The checks engine. The checks of terms, classes, properties and individuals, and what a module still
needs for its next stage, have one implementation: in JavaScript (editor/checks.js), so that the editor
in the browser finds exactly what `termloom validate`, the website build and CI find.

termloom runs it in V8, the JavaScript engine of Chrome and Node.js, which the `mini-racer` package brings
with it: nothing else to install. On a system mini-racer has no build for, it uses Node.js instead, if it
is installed. The editor's modules are ES modules; `bundle` joins the ones the engine needs into one
script for V8, each in its own scope, as the browser would load them.

The engine reads the Turtle that `termloom fmt` writes. A file that rdflib can read but the engine can't
(Turtle written by other tools) is passed to it as termloom writes it, so the checks see the same data.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from functools import cache
from pathlib import Path

from .project import LoadedProject, is_shape_file

EDITOR = Path(__file__).parent / "editor"
ENGINE = EDITOR / "engine.mjs"  # the engine as a Node.js program
NODE_MAJOR = 20


class EngineError(RuntimeError):
    pass


# -- the engine's modules, as one script -------------------------------------------------------------

IMPORT = re.compile(r'^import \{([^}]*)\} from "\./([a-z-]+)\.js";[ \t]*$', re.MULTILINE)
EXPORT_DECLARATION = re.compile(r"^export ((?:async )?function\*? |class |const |let )([A-Za-z_$][\w$]*)", re.MULTILINE)
EXPORT_LIST = re.compile(r"^export \{([^}]*)\};?[ \t]*$", re.MULTILINE)


def _names(spec: str) -> list[tuple[str, str]]:
    """`a, b as c` -> [(a, a), (b, c)]."""
    out = []
    for part in filter(None, (x.strip() for x in spec.split(","))):
        name, _, alias = part.partition(" as ")
        out.append((name.strip(), (alias or name).strip()))
    return out


@cache
def bundle(entry: str = "checks") -> str:
    """The module `entry` and the modules it imports, as one script: each module runs in its own function
    scope, in strict mode, after those it imports, and its exports are the object `__m_<name>`."""
    order: list[str] = []
    sources: dict[str, str] = {}

    def visit(name: str, path: tuple[str, ...] = ()) -> None:
        if name in sources:
            return
        if name in path:
            raise EngineError(f"the editor's modules import each other in a loop: {' -> '.join((*path, name))}")
        text = (EDITOR / f"{name}.js").read_text(encoding="utf-8")
        for _, dep in IMPORT.findall(text):
            visit(dep, (*path, name))
        sources[name] = text
        order.append(name)

    visit(entry)
    parts = []
    for name in order:
        text = sources[name]
        imports = [f"const {{ {', '.join(n if n == a else f'{n}: {a}' for n, a in _names(spec))} }} = __m_{dep};"
                   for spec, dep in IMPORT.findall(text)]
        exported = [n for _, n in EXPORT_DECLARATION.findall(text)]
        exported += [f"{a}: {n}" if a != n else n for spec in EXPORT_LIST.findall(text) for n, a in _names(spec)]
        body = EXPORT_LIST.sub("", EXPORT_DECLARATION.sub(r"\1\2", IMPORT.sub("", text)))
        if re.search(r"^\s*(import|export)\b", body, re.MULTILINE):
            raise EngineError(f"editor/{name}.js has an import or export the engine can't bundle")
        parts.append(f"const __m_{name} = (() => {{\n\"use strict\";\n{chr(10).join(imports)}\n{body}\n"
                     f"return {{ {', '.join(exported)} }};\n}})();\n")
    return "".join(parts)


# -- running it --------------------------------------------------------------------------------------


def node() -> str:
    """The Node.js program, or an EngineError that says what to do."""
    exe = shutil.which("node")
    if exe is None:
        raise EngineError("termloom runs its checks with the mini-racer package, which has no build for this "
                          f"system. Install Node.js (version {NODE_MAJOR} or later) from https://nodejs.org, or "
                          "with your package manager, and termloom uses that instead.")
    return exe


@cache
def _v8():
    """A V8 context with the engine loaded, or None when mini-racer isn't installed (or TERMLOOM_ENGINE=node)."""
    if os.environ.get("TERMLOOM_ENGINE") == "node":
        return None
    try:
        from py_mini_racer import MiniRacer
    except ImportError:
        return None
    ctx = MiniRacer()
    ctx.eval(bundle("checks") + "function __check(input) { return JSON.stringify(__m_checks.checkProject(JSON.parse(input))); }")
    return ctx


def run(payload: dict) -> dict:
    text = json.dumps(payload, ensure_ascii=False)
    ctx = _v8()
    if ctx is not None:
        from py_mini_racer import JSEvalException

        try:
            return json.loads(ctx.call("__check", text))
        except JSEvalException as e:
            message = str(e).strip().splitlines()
            raise EngineError("The checks engine failed: " + (message[0] if message else type(e).__name__)) from e
    result = subprocess.run([node(), str(ENGINE)], input=text, capture_output=True, check=False,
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

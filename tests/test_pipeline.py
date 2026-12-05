import re

from rdflib import URIRef

from termloom.authoring import ConceptSpec, add_concept
from termloom.config import load_config
from termloom.ontology import add_class, add_property
from termloom.pipeline import readiness, run_questions
from termloom.project import load_project
from termloom.validate import validate


def set_stage(project_dir, stage):
    p = project_dir / "ontology.yaml"
    p.write_text(re.sub(r"stage: [a-z-]+", f"stage: {stage}", p.read_text()))
    return load_config(project_dir)


def rules(cfg):
    return {(i.rule, i.focus.rsplit("/", 1)[-1]) for i in validate(load_project(cfg))}


def test_term_checks_in_every_stage(config):
    add_concept(config, ConceptSpec(label="Lorry", module="fleet", definition="A lorry with a closed body.",
                                    broader=["truck"], synonyms=["van"]))
    add_concept(config, ConceptSpec(label="Cars and bikes", module="fleet", definition="Things with wheels.",
                                    broader=["vehicle"]))
    found = rules(config)
    assert ("circular-definition", "lorry") in found
    assert ("circular-definition", "truck") not in found  # "vehicle" comes later; "motor vehicle" isn't circular
    assert ("compound-name", "cars-and-bikes") in found
    assert ("synonym-is-other-term", "lorry") in found  # "van" is another term's name
    # Truck has the synonym "lorry", now also the name of a term.
    assert ("synonym-is-other-term", "truck") in found


def test_checks_that_wait_for_a_stage(project_dir):
    cfg = set_stage(project_dir, "vocabulary")
    found = {r for r, _ in rules(cfg)}
    assert "single-narrower" not in found and "missing-translation" not in found
    cfg = set_stage(project_dir, "thesaurus")
    found = rules(cfg)
    # Only Truck is narrower than Vehicle; Van's broader term "vehicle" too, so Vehicle has two.
    assert ("single-narrower", "vehicle") not in found
    assert ("missing-translation", "vehicle") in found  # names in nl, but no Dutch definitions


def test_properties_need_domain_and_range_from_the_ontology_stage(project_dir):
    cfg = set_stage(project_dir, "taxonomy")
    add_class(cfg, "fleet", "Vehicle", term="vehicle", definition="A vehicle in our fleet.")
    add_property(cfg, "fleet", "has driver")
    assert "property-domain-range" not in {r for r, _ in rules(cfg)}
    cfg = set_stage(project_dir, "ontology")
    assert ("property-domain-range", "hasDriver") in rules(cfg)


def test_readiness_lists_what_the_next_stage_needs(project_dir):
    cfg = set_stage(project_dir, "taxonomy")
    r = readiness(load_project(cfg))["fleet"]
    assert r.next == "thesaurus" and not r.ready
    by_text = {c.text: c for c in r.checks}
    assert by_text["Every term has a definition"].ok
    assert by_text["The module has a steward"].ok
    assert by_text["Every term has a broader term, or is a top term"].ok
    translations = by_text["Names and definitions in every language (en, nl)"]
    assert not translations.ok and translations.detail == "0 of 4 terms" and len(translations.items) == 4
    assert by_text["Synonyms are recorded"].ok
    assert {c.stage for c in r.checks} == {"metadata", "taxonomy", "thesaurus"}
    assert "Competency questions are written down" not in by_text  # that's for later


def test_competency_questions_are_run_against_the_data_and_examples(project_dir):
    cfg = set_stage(project_dir, "ontology")
    (project_dir / "questions").mkdir()
    (project_dir / "examples").mkdir()
    (project_dir / "examples" / "fleet.ttl").write_text(
        "@prefix t: <https://example.org/test/> .\n<https://example.org/data/truck-1> a t:truck .\n")
    (project_dir / "questions" / "fleet.yaml").write_text("""
- question: Which kinds of vehicle are there?
  query: SELECT ?k WHERE { ?k skos:broader t:vehicle }
  expect: [truck, van]
- question: Are there vehicles without a name?
  query: SELECT ?k WHERE { ?k skos:broader t:vehicle . FILTER NOT EXISTS { ?k skos:prefLabel ?n } }
  expect: none
- question: Which trucks do we have?
  query: SELECT ?x WHERE { ?x a t:truck }
  data: examples/fleet.ttl
- question: Which drivers drive which truck?
  query: SELECT ?d WHERE { ?d t:drives ?x }
- question: Who maintains a vehicle?
- question: Broken
  query: SELECT WHERE {
""")
    project = load_project(cfg)
    assert URIRef("https://example.org/data/truck-1") not in set(project.data.subjects())  # examples stay apart
    results = run_questions(project)["fleet"]
    assert [r.status for r in results] == ["pass", "pass", "pass", "fail", "open", "error"]
    issues = [i for i in validate(load_project(cfg)) if i.rule == "competency-question"]
    assert [i.severity for i in issues] == ["error", "warning"]
    assert "Which drivers drive which truck?" in issues[1].message
    r = readiness(load_project(cfg))["fleet"]
    by_text = {c.text: c for c in r.checks}
    assert by_text["Competency questions are written down"].ok
    assert by_text["Every competency question has a query that answers it"].detail == "3 of 6 answered"
    assert by_text["Example data shows the ontology in use"].ok


def test_question_files_are_checked(project_dir):
    (project_dir / "questions").mkdir()
    (project_dir / "questions" / "nope.yaml").write_text("- question: x\n")
    (project_dir / "questions" / "fleet.yaml").write_text("- query: SELECT * {}\n- question: y\n  data: missing.ttl\n")
    messages = [i.message for i in validate(load_project(load_config(project_dir))) if i.rule == "competency-question"]
    assert any("there is no module 'nope'" in m for m in messages)
    assert any("question 1: needs 'question'" in m for m in messages)
    assert any("missing.ttl doesn't exist" in m for m in messages)


def test_module_page_and_editor_show_the_stage_and_what_is_missing(project_dir, tmp_path_factory):
    import json

    from termloom.cli import main

    cfg = set_stage(project_dir, "ontology")
    (project_dir / "questions").mkdir()
    (project_dir / "questions" / "fleet.yaml").write_text(
        "- question: Which kinds of vehicle are there?\n  query: SELECT ?k WHERE { ?k skos:broader t:vehicle }\n"
        "- question: Who maintains a vehicle?\n")
    out = tmp_path_factory.mktemp("site")
    assert main(["-C", str(cfg.root), "build", "--out", str(out)]) == 0
    page = (out / "m" / "fleet.html").read_text()
    assert "Before the next stage, <strong>Knowledge graph</strong>" in page
    assert "Competency questions are written down" in page and "The ontology has classes" in page
    assert "<h2 id=\"questions\">Competency questions</h2>" in page and "no query yet" in page
    settings = json.loads((out / "edit" / "settings.json").read_text())
    fleet = settings["modules"][0]
    assert fleet["stage"] == "ontology" and fleet["stageLabel"] == "Ontology"
    assert fleet["readiness"]["next"] == "knowledge-graph" and not fleet["readiness"]["ready"]
    assert settings["stages"]["thesaurus"] == "Thesaurus"


def test_readiness_command(project_dir, capsys):
    from termloom.cli import main

    assert main(["-C", str(project_dir), "readiness"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Fleet: Taxonomy, next thesaurus\n")
    assert "  Thesaurus (next stage)\n" in out and "✗ Names and definitions in every language (en, nl) (0 of 4 terms)" in out
    assert "Not yet ready for the thesaurus stage." in out
    assert main(["-C", str(project_dir), "readiness", "nope"]) == 1

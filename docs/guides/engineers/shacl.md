# Write SHACL rules

Besides termloom's built-in [rules](../../reference/validation-rules.md), every project checks its terms
against the [SHACL](https://www.w3.org/TR/shacl/) rules in `shapes/`. `termloom init` puts four there:
every term needs a name, a definition, a module and a status. Add your own for your conventions.

## The message is the rule

People see a rule's `sh:message`, after the term's name:

```text
ERROR    Roasted bean (rst:roasted-bean): has no definition yet (or more than one in the same language).
```

So write the message as the end of a sentence about the term, in plain words, saying what to do.

## Example: definitions of a sensible length

Add to `shapes/vocabulary.ttl`, or a new file in `shapes/`:

```turtle
shapes:ConceptDefinitionLength
    sh:path skos:definition ;
    sh:minLength 20 ;
    sh:maxLength 400 ;
    sh:severity sh:Warning ;
    sh:message "has a very short or very long definition; aim for one or two sentences." .
```

and add it to the term shape's properties:

```turtle
shapes:ConceptShape
    a sh:NodeShape ;
    sh:targetClass skos:Concept ;
    sh:property shapes:ConceptDefinition,
        shapes:ConceptDefinitionLength,
        shapes:ConceptModule,
        shapes:ConceptName,
        shapes:ConceptStatus .
```

`sh:severity sh:Warning` makes it a warning: reported, but it doesn't block pull requests. Without it a
rule is an error. Use `sh:Info` for hints.

## More examples

**Approved terms need an example:**

```turtle
shapes:ApprovedNeedsExample
    a sh:NodeShape ;
    sh:targetClass skos:Concept ;
    sh:sparql [
        sh:message "is approved but has no example; add one with skos:example." ;
        sh:select """
            PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
            PREFIX adms: <http://www.w3.org/ns/adms#>
            PREFIX admsstatus: <http://purl.org/adms/status/>
            SELECT $this WHERE {
                $this adms:status admsstatus:Completed .
                FILTER NOT EXISTS { $this skos:example ?e }
            }"""
    ] .
```

**A Dutch name for every term**, once you translate:

```turtle
shapes:DutchName
    a sh:NodeShape ;
    sh:targetClass skos:Concept ;
    sh:severity sh:Warning ;
    sh:sparql [
        sh:message "has no Dutch name yet." ;
        sh:select """
            PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
            SELECT $this WHERE {
                FILTER NOT EXISTS { $this skos:prefLabel ?l . FILTER(lang(?l) = "nl") }
            }"""
    ] .
```

## Try it

```bash
termloom validate
```

The rules are also published with the website (`downloads/<prefix>-shapes.ttl`), so others can
check their data against them. `shapes` in `ontology.yaml` lists the folders to read.

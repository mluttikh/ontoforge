# Build an ontology on top of the vocabulary

When a module's terms are agreed, you can describe the things they stand for: which kinds of things
exist, what they have, and how they relate. That is an ontology of OWL classes and properties.
termloom keeps it next to the terms, in the same repository, checks it in plain language and shows it
on the website. Read [Terms and classes](../../concepts/terms-and-classes.md) first for how the two fit
together.

This guide continues the roastery project from the [tutorial](../../getting-started/tutorial/1-create.md).

## Add classes for your terms

A class usually models a term. `--term` gives the class the term's names (in every language) and
definition, and a link to the term:

<!-- test -->
```bash
termloom add-class --module beans --term coffee-bean --status approved
termloom add-class --module beans --term green-bean --subclass-of "Coffee bean"
termloom add-class --module beans --term roasted-bean --subclass-of "Coffee bean"
```

Each class gets its own file, `vocab/beans/_ontology/CoffeeBean.ttl` and so on, and an identifier in
the ontology's namespace: `https://data.example.com/def/ontology/CoffeeBean`. Class ids are made from
the name in the usual OWL style (`CoffeeBean`); give `--id` to choose another.

A class doesn't need a term. `--subclass-of` takes a class of this ontology (by name or id) or of
another one (`schema:Place`, or a full IRI):

<!-- test -->
```bash
termloom add-class --module beans --label "Growing region" \
    --definition "An area where coffee is grown, such as a country or a valley." --subclass-of schema:Place
```

## Add properties

A property links things (an *object property*: a bean is grown in a region) or holds a value (a
*datatype property*: a roasted bean has a roast date). termloom picks the kind from the range:

<!-- test -->
```bash
termloom add-property --module beans --label "grown in" --domain "Coffee bean" --range "Growing region" \
    --definition "The region where the beans were grown."
termloom add-property --module beans --label "roast date" --domain "Roasted bean" --range date \
    --definition "The day the beans were roasted."
termloom validate
```

Ranges in words are `text`, `number`, `whole number`, `yes/no`, `date`, `date and time`, `time`,
`duration`, `link` and `language text`; anything else is a class, or an `xsd:` datatype. Mistakes are
refused before anything is written, such as a datatype property whose range is a class:

<!-- test: fails -->
```bash
termloom add-property --module beans --label "origin" --kind datatype --range "Growing region"
```

See [`add-class`](../../reference/commands.md#add-class) and
[`add-property`](../../reference/commands.md#add-property) for every option.

## Add rules

Rules (OWL restrictions) say what every member of a class has, for example that every roasted bean has
exactly one roast date. The easiest way to add them is the [editor](../stewards/editor.md#classes-and-properties)
(`termloom edit`), one line per rule. You can also write them in the class's file, or in Protégé
(below). In `vocab/beans/_ontology/RoastedBean.ttl`:

```turtle
rsto:RoastedBean
    a owl:Class ;
    rdfs:subClassOf rsto:CoffeeBean,
        [ a owl:Restriction ;
          owl:onProperty rsto:roastDate ;
          owl:cardinality "1"^^xsd:nonNegativeInteger ] ;
    ...
```

Run `termloom fmt` afterwards. The website and the pull-request summary put rules in words: *roast
date: exactly 1*. Axioms about several classes at once, such as `owl:AllDisjointClasses`, go in the
module's `_ontology.ttl`.

## Add individuals

An individual is one particular thing, rather than a kind of thing: the roast level *Dark roast*, the
farm *Finca La Esperanza*. Use them for the values a code list allows, and for things everyone refers
to. (Data about everyday batches belongs in your systems, not in the ontology.)

```bash
termloom add-individual --module beans --label "Dark roast" --type RoastLevel \
    --definition "Roasted until the beans are dark brown and oily."
termloom add-individual --module beans --label "Finca La Esperanza" --type Farm \
    --value "altitude=1650"
```

Each individual has a file in the module's `_individuals/` folder, named after its identifier
(`dark-roast.ttl`), and is an `owl:NamedIndividual` and a member of its classes. `--value property=value`
gives it a value: an individual's identifier for a relationship, otherwise a text, number or date
that fits the property's kind of value. In the [editor](../stewards/editor.md#classes-and-properties),
**+ Individual** on a class starts one, and the form offers the properties meant for its classes.

Individuals get their own namespace, so their web addresses never clash with those of terms or
classes. By default it is `<base_iri>id/` (or `…/id/` next to a `base_iri` that ends in `/def/`), with
the prefix `<prefix>id`:

```yaml
individuals:
  iri: https://data.example.com/id/   # default: see above
  prefix: rstid                       # default: prefix + "id"
```

`termloom validate` checks individuals too: that each is a member of a class that exists, isn't a
member of two classes that never overlap, and has values that fit their properties. A date must look
like `2026-12-06`, a relationship must link to an individual, and a property meant for another class
is a warning. The website has a page for every individual, and class pages list their members.

## Check it

`termloom validate` checks the ontology along with the terms: every class and property needs a name,
a module (`rdfs:isDefinedBy`) and preferably a definition; references to classes, properties and terms
must exist; ranges must fit the kind of property; subclass links can't form a loop. See
[Validation rules](../../reference/validation-rules.md) for the full list.

It also finds classes that can never have members, and says why, without a reasoner:

- a class that is a kind of two classes that never overlap (`owl:disjointWith`,
  `owl:AllDisjointClasses`);
- counts that contradict each other, also with rules inherited from broader classes, or with a
  property that has at most one value (`owl:FunctionalProperty`): *at least 2* and *at most 1*;
- *only X* together with *at least one Y*, where X and Y never overlap;
- *at least one Y* where the property's values (its `rdfs:range`) never overlap with Y.

```text
ERROR    Roasted bean (rsto:RoastedBean): can never have members: roast date must have at least 2, and at most 1 (from Coffee bean).  [vocab/beans/_ontology/RoastedBean.ttl]
```

These are the mistakes people make by hand. A full OWL reasoner finds every case: see
[Run a reasoner](reasoner.md).

## On the website

`termloom build` makes a page for every class and property. A class page shows what it is a kind
of, its kinds, its rules in words, its properties (including those it inherits) and the term it
models; the term's page links back. Module pages list the classes as a tree, and the Turtle download
includes the ontology with its `owl:Ontology` header.

Visitors can comment on classes and suggest changes, like on terms. The feedback goes to the module's
steward. If you use the [feedback bot](../admins/feedback-bot.md) and changed `ontology.iri`, set
`ONTOLOGY_IRI` in its `wrangler.toml` too.

## In Protégé

[`merge` and `split`](protege.md) include the ontology: `merge` adds the `owl:Ontology` header (made
from `ontology` in `ontology.yaml`, with your `imports`), and `split` puts new classes and properties
in `_ontology/` and leaves the header out again.

## Settings

```yaml
ontology:
  iri: https://data.example.com/def/ontology/   # default: base_iri + "ontology/"
  prefix: rsto                                  # default: prefix + "o"
  title: Roastery ontology                      # default: the title + " ontology"
  imports: [https://schema.org/]                # owl:imports in the header
individuals:
  iri: https://data.example.com/id/             # default: base_iri + "id/"
```

Choose `iri` once, before you publish: like term identifiers, class identifiers are permanent.
See [Settings](../../reference/settings.md).

## Who looks after what

The ontology lives in the `_ontology/` folders, so a `CODEOWNERS` file can ask ontology engineers to
review changes there while stewards keep reviewing the terms:

```text
/vocab/*/_ontology/   @acme/ontology-engineers
/vocab/*/_ontology.ttl @acme/ontology-engineers
```

The editor on the website edits terms only.

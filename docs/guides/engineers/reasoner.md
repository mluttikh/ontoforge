# Run a reasoner

`termloom validate` and the editor find the common mistakes in an ontology without a reasoner: a class
that is a kind of two classes that never overlap, or counts that contradict each other. See
[Check it](ontology.md#check-it). An **OWL reasoner** finds every case, however it comes about: through
a property's range, an *only* rule three classes up, or an individual that ends up in two classes that
never overlap. termloom runs one and explains what it finds in sentences.

```text
ERROR    Shipment (acmeo:Shipment): can never have members (HermiT), because: every Shipment has a rule, has shipper: exactly 1 Shipper; every Shipper is a Party; nothing is both a Party and a Shipper.  [vocab/shipping/_ontology/Shipment.ttl]
ERROR    The ontology contradicts itself (HermiT), because: Acme Shipping is a Shipper; nothing is both a Party and a Shipper; every Shipper is a Party.  [vocab/shipping/_individuals/acme-shipping.ttl]
```

The reasons are the statements that together cause the problem. Change or remove one of them; usually
the newest one is the mistake. A contradiction is serious: from a contradiction anything follows, so
other tools may draw nonsense from the data.

## Set it up on your computer

The reasoner runs in [ROBOT](https://robot.obolibrary.org), a Java tool. You need:

1. **Java** 11 or newer, for example from <https://adoptium.net>, or `brew install openjdk`.
2. **robot.jar** from <https://github.com/ontodev/robot/releases>.

Then:

```bash
export ROBOT_JAR=~/tools/robot.jar     # or: termloom reason --robot ~/tools/robot.jar
termloom reason
```

termloom finds Java through `JAVA_HOME`, or on the `PATH`. If you installed ROBOT's `robot` script
instead, termloom uses that.

## Which reasoner?

| | HermiT (default) | ELK |
|---|---|---|
| Handles | all of OWL | most rules; it ignores *only*, *at most* and *not*, and handles counts only partly |
| Speed | fine for thousands of classes | fast for hundreds of thousands |

Choose with `--reasoner elk`, or for the project with `reasoner` in `ontology.yaml`. HermiT doesn't
handle dates and other values outside OWL 2's datatypes (`xsd:date`, `xsd:gYear`, ...). termloom
treats those as plain text for the reasoner, so they never stop it; the reasoner only can't draw
conclusions about the values themselves.

The reasoner reads the whole project as `termloom merge` makes it: terms, classes, properties and
individuals. Copies of [external ontologies](external.md) are left out.

## On every pull request

```yaml
reasoner: hermit   # or elk
```

in `ontology.yaml` switches on the **Reasoner** workflow (`.github/workflows/reasoner.yml`). It runs
the reasoner on every pull request that changes the vocabulary, and marks the files with problems, like
the ontology checks. It installs Java, and downloads ROBOT from GitHub and checks its checksum.
Without the setting it stops at once. Projects made before this workflow existed can copy it from a
new project (`termloom init`). On company runners without internet access, see
[GitHub in your company](../admins/company-github.md).

## Reasoner or checks on data?

A reasoner works with the ontology's rules, which say what is true. A shipment without a shipper isn't
a mistake for a reasoner: it concludes that there is a shipper, nobody wrote it down. To catch data
that is incomplete, use [checks on data](shacl.md#checks-on-data-for-a-class).

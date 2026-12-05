"""Namespaces and vocabulary constants used throughout ontoforge."""

from rdflib import Namespace
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS, XSD

ADMS = Namespace("http://www.w3.org/ns/adms#")
ADMS_STATUS = Namespace("http://purl.org/adms/status/")
SH = Namespace("http://www.w3.org/ns/shacl#")
DCAT = Namespace("http://www.w3.org/ns/dcat#")
SCHEMA = Namespace("https://schema.org/")
PROV = Namespace("http://www.w3.org/ns/prov#")

STANDARD_PREFIXES: dict[str, str] = {
    "adms": str(ADMS),
    "admsstatus": str(ADMS_STATUS),
    "dcat": str(DCAT),
    "dcterms": str(DCTERMS),
    "owl": str(OWL),
    "prov": str(PROV),
    "rdf": str(RDF),
    "rdfs": str(RDFS),
    "schema": str(SCHEMA),
    "sh": str(SH),
    "skos": str(SKOS),
    "xsd": str(XSD),
}

# Friendly status names <-> ADMS status IRIs.
STATUSES = {
    "draft": ADMS_STATUS.UnderDevelopment,
    "approved": ADMS_STATUS.Completed,
    "deprecated": ADMS_STATUS.Deprecated,
    "withdrawn": ADMS_STATUS.Withdrawn,
}
STATUS_NAMES = {v: k for k, v in STATUSES.items()}

MAPPING_PROPERTIES = {
    SKOS.exactMatch: "Exact match",
    SKOS.closeMatch: "Close match",
    SKOS.broadMatch: "Broader match",
    SKOS.narrowMatch: "Narrower match",
    SKOS.relatedMatch: "Related match",
    RDFS.seeAlso: "See also",
}

__all__ = [
    "ADMS",
    "ADMS_STATUS",
    "DCAT",
    "DCTERMS",
    "MAPPING_PROPERTIES",
    "OWL",
    "PROV",
    "RDF",
    "RDFS",
    "SCHEMA",
    "SH",
    "SKOS",
    "STANDARD_PREFIXES",
    "STATUSES",
    "STATUS_NAMES",
    "XSD",
]

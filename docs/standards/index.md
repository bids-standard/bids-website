# BIDS Standards

The BIDS specification is backed by a growing set of companion standards that make it
usable by software as well as researchers. A YAML-based schema renders the specification's
rules in declarative form so tools like the BIDS Validator can check datasets for compliance automatically.
Related standards extend that same machine-readable approach to statistical modeling and to
running BIDS-compatible applications. These efforts let BIDS evolve without forcing every tool
that depends on BIDS to reimplement its logic from scratch.

You can find further information for:

-   the [BIDS specification](./bids_specification/index.md)
-   the [BIDS schema](./schema/index.md)
-   the [BIDS statistical model specification](.//bids_stats_model/index.md)
-   the [BIDS apps specification](./bids_app_specification/index.md)

## BIDS among other standards and archives

BIDS is one of many standards for neuroscience data, and it is connected to the others:
data archives accept datasets organized in BIDS,
BIDS organizes files stored in other standards and formats such as NWB, NIfTI or EDF,
uses vocabularies such as HED for annotation,
and has inspired dataset organization standards in neighboring fields.

The graph below shows BIDS and the resources it is linked to.
It comes from the ecosystem graph of [NeuroSchema](https://neuroschema.org/),
a curated catalog of neuroscience ontologies, schemas, vocabularies and data standards.
Zoom and pan to look around, and click a resource to see how it is linked to BIDS and the source of that link.

<iframe class="neuroschema-embed"
        src="https://neuroschema.org/ecosystem/embed/?only=bids&amp;labelText=2&amp;headText=1.5"
        title="BIDS in the NeuroSchema ecosystem graph"
        loading="lazy"></iframe>

[Open the whole ecosystem graph on NeuroSchema](https://neuroschema.org/ecosystem/?focus=bids),
where BIDS is shown among all cataloged standards and archives.
The links are collected by NeuroSchema, largely from the
[BBQS standards paper](https://github.com/brain-bbqs/standards_paper), and are still being verified:
if one is missing or wrong,
[report it to NeuroSchema](https://github.com/sensein/neuroschema/issues/new?template=report-problem.yml).

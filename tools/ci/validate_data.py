"""Validate the YAML files under data/ against the LinkML schema.

Every YAML file under data/ has to be listed in TARGETS,
so that a new file cannot be added without a model for it.
The lists of values in the schema are compared with where they come from:
the tables of the pages under docs/tools/, and the specification submodule.

Run from anywhere (needs ``linkml`` and ``ruamel.yaml``)::

    python tools/ci/validate_data.py
"""

import json
import re
import sys
from pathlib import Path

import jsonschema
from linkml.generators.jsonschemagen import JsonSchemaGenerator
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

# the parser the website uses (YAML 1.2): unquoted 098 is 98, yes is "yes"
yaml = YAML(typ="safe", pure=True)

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
SCHEMA = ROOT / "schema" / "website_data.yaml"

# file, relative to data/ -> class of the file, or of each item of a list
TARGETS = {
    "grants.yml": "Grant",
    "datasets.yml": "DatasetSource",
    "working_groups.yml": "WorkingGroup",
    "people/advisory.yml": "PeopleGroup",
    "people/maintainers.yml": "PeopleGroup",
    "people/past_maintainers.yml": "PeopleGroup",
    "people/steering.yml": "PeopleGroup",
    "people/past_steering.yml": "PeopleGroup",
    "beps/beps.yml": "Bep",
    "beps/beps_completed.yml": "CompletedBep",
    "beps/beps_other.yml": "OtherBep",
    "tools/converters.yml": "Converter",
    "tools/tools.yml": "Tool",
    "tools/apps.yml": "AppList",
}

# git submodules with other projects' files
NOT_OURS = ("datasets/examples/",)


def data_files(data_dir: Path = DATA_DIR) -> list[str]:
    """List the YAML files under data/ that are this repository's own."""
    files = [
        p.relative_to(data_dir).as_posix()
        for suffix in ("*.yml", "*.yaml")
        for p in data_dir.rglob(suffix)
    ]
    return sorted(f for f in files if not f.startswith(NOT_OURS))


def json_schema() -> dict:
    """Turn the LinkML schema into JSON Schema.

    Classes are closed, so that a misspelled key is an error,
    and keys keep the spelling of their alias (`given-names`).
    """
    generator = JsonSchemaGenerator(
        str(SCHEMA), not_closed=False, preserve_names=True
    )
    return json.loads(generator.serialize())


def label(record, index: int) -> str:
    """Name a record by what a person would look for in the file."""
    if isinstance(record, dict):
        for key in ("number", "name", "gh", "source", "title", "group"):
            if record.get(key):
                return f"{key}: {record[key]}"
    return f"item {index + 1}"


def validate_file(
    file: str, schema: dict, data_dir: Path = DATA_DIR
) -> list[str]:
    """Return one message per problem found in a data file."""
    if file not in TARGETS:
        return [
            f"{file}: no model; add a class to {SCHEMA.name} "
            "and list the file in TARGETS of tools/ci/validate_data.py"
        ]
    target = TARGETS[file]
    try:
        content = yaml.load((data_dir / file).read_text(encoding="utf8"))
    except YAMLError as error:
        return [f"{file}: not valid YAML: {' '.join(str(error).split())}"]
    is_list = isinstance(content, list)
    cls = jsonschema.validators.validator_for(schema)
    validator = cls({"$ref": f"#/$defs/{target}", "$defs": schema["$defs"]})
    messages = []
    for i, record in enumerate(content if is_list else [content]):
        where = f" [{label(record, i)}]" if is_list else ""
        for error in sorted(validator.iter_errors(record), key=str):
            at = "/".join(str(p) for p in error.absolute_path)
            at = f" at {at}" if at else ""
            messages.append(f"{file}{where}{at}: {error.message}")
    return messages


def check_enums(schema: dict, root: Path = ROOT) -> list[str]:
    """Compare enums of the schema with the pages and the specification."""

    def enum(name: str) -> set[str]:
        return set(schema["$defs"][name]["enum"])

    def difference(name: str, source: str, values: set[str]) -> list[str]:
        if enum(name) == values:
            return []
        return [
            f"{SCHEMA.name}: {name} differs from {source}: "
            f"{sorted(enum(name) ^ values)}"
        ]

    messages = []

    # a category of tools needs a table, or its tools are on no page
    page = "docs/tools/others.md"
    tables = set(re.findall(r'category="([^"]+)"', (root / page).read_text()))
    messages += difference("ToolCategory", f"the tables of {page}", tables)

    # an active converter needs a data type that has a table
    page = "docs/tools/converters.md"
    calls = re.findall(r"data_type=(.+?)\) }}", (root / page).read_text())
    tables = {t for call in calls for t in re.findall(r'"([^"]+)"', call)}
    messages += [
        f"{page}: no ConverterDataType {t!r} in {SCHEMA.name}"
        for t in sorted(tables - enum("ConverterDataType"))
    ]
    converters = yaml.load((root / "data/tools/converters.yml").read_text())
    messages += [
        f"tools/converters.yml [name: {c['name']}]: in no table of {page}, "
        f"which has tables for {sorted(tables)}"
        for c in converters
        if c.get("status") == "active"
        and not tables & set(c.get("data_types") or [])
    ]

    # values of the specification, if its submodule is checked out
    objects = "specification/src/schema/objects"
    if not (root / objects).exists():
        print(f"{objects} not found: not compared with the specification")
        return messages
    source = f"{objects}/datatypes.yaml"
    datatypes = set(yaml.load((root / source).read_text()))
    messages += difference("Datatype", source, datatypes)
    # the table of apps has a column for each of raw and derivative,
    # so they only have to be values of DatasetType
    source = f"{objects}/metadata.yaml"
    enums = yaml.load((root / objects / "enums.yaml").read_text())
    dataset_types = {
        # "objects.enums.raw.value", or the value itself
        enums[value["$ref"].split(".")[2]]["value"]
        if isinstance(value, dict)
        else value
        for value in yaml.load((root / source).read_text())["DatasetType"][
            "enum"
        ]
    }
    messages += [
        f"{SCHEMA.name}: AppDatasetType {value!r} is not a DatasetType "
        f"of {source}: {sorted(dataset_types)}"
        for value in sorted(enum("AppDatasetType") - dataset_types)
    ]
    return messages


def main() -> int:
    schema = json_schema()
    files = data_files()
    messages = [m for f in files for m in validate_file(f, schema)]
    messages += check_enums(schema)
    for message in messages:
        print(message)
    print(f"{len(files)} file(s) checked, {len(messages)} problem(s)")
    return 1 if messages else 0


if __name__ == "__main__":
    sys.exit(main())

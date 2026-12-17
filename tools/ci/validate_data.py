"""Validate the YAML files under data/ against the LinkML schema.

Every YAML file under data/ has to be listed in TARGETS,
so that a new file cannot be added without a model for it.

Run from anywhere (needs ``linkml`` and ``ruamel.yaml``)::

    python tools/ci/validate_data.py
"""

import json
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


def main() -> int:
    schema = json_schema()
    files = data_files()
    messages = [m for f in files for m in validate_file(f, schema)]
    for message in messages:
        print(message)
    print(f"{len(files)} file(s) checked, {len(messages)} problem(s)")
    return 1 if messages else 0


if __name__ == "__main__":
    sys.exit(main())

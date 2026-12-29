"""Test the validation of the data files against the LinkML schema."""

import importlib.util
import shutil
from pathlib import Path

import pytest

pytest.importorskip("linkml")

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "validate_data", ROOT / "tools" / "ci" / "validate_data.py"
)
validate_data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validate_data)


@pytest.fixture(scope="module")
def schema():
    return validate_data.json_schema()


def problems(tmp_path, schema, file, text):
    """Validate text as if it were the content of a data file."""
    path = tmp_path / file
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    return validate_data.validate_file(file, schema, tmp_path)


def test_enums_agree_with_pages_and_specification(schema):
    assert validate_data.check_enums(schema) == []


def test_dataset_type_unknown_to_the_specification_is_reported(
    tmp_path, schema
):
    objects = "specification/src/schema/objects"
    if not (ROOT / objects).exists():
        pytest.skip("the specification submodule is not checked out")
    for file in (
        "docs/tools/others.md",
        "docs/tools/converters.md",
        "data/tools/converters.yml",
        f"{objects}/datatypes.yaml",
        f"{objects}/enums.yaml",
    ):
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / file, tmp_path / file)
    (tmp_path / objects / "metadata.yaml").write_text(
        "DatasetType:\n  enum:\n  - $ref: objects.enums.raw.value\n"
    )
    messages = validate_data.check_enums(schema, tmp_path)
    assert len(messages) == 1
    assert "AppDatasetType 'derivative'" in messages[0]


def test_tool_category_without_a_table_is_reported(tmp_path, schema):
    for file in ("docs/tools/converters.md", "data/tools/converters.yml"):
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / file, tmp_path / file)
    page = (ROOT / "docs/tools/others.md").read_text()
    (tmp_path / "docs/tools/others.md").write_text(
        page.replace('category="analysis"', 'category="analyses"')
    )
    messages = validate_data.check_enums(schema, tmp_path)
    assert len(messages) == 1
    assert "['analyses', 'analysis']" in messages[0]


def test_every_data_file_has_a_model():
    assert set(validate_data.data_files()) == set(validate_data.TARGETS)


@pytest.mark.parametrize("file", sorted(validate_data.TARGETS))
def test_data_file_is_valid(file, schema):
    assert validate_data.validate_file(file, schema) == []


GRANT = """\
-   source: NIMH 1ZIAMH002977-01
    {key}: {url}
    contribution: OpenNeuroPET
"""


@pytest.mark.parametrize(
    "key, url, expected",
    [
        # a misspelled key; a stray quote
        ("uyl", "https://reporter.nih.gov/project-details/10489085", "uyl"),
        ("url", 'https://www.nsf.gov/showAward?AWD_ID=1760950"', "match"),
    ],
)
def test_grant_slips_are_caught(tmp_path, schema, key, url, expected):
    grant = GRANT.format(key=key, url=url)
    messages = problems(tmp_path, schema, "grants.yml", grant)
    assert len(messages) == 1
    assert expected in messages[0]
    assert "NIMH 1ZIAMH002977-01" in messages[0]


BEP = """\
-   number: {number}
    title: Quantitative MRI
{link}    leads:
    -   given-names: Gilles
        family-names: de Hollander
    content:
    -   raw
    google_doc_created: 2017-02
    pull_request_created: 2020-06
    pull_request_merged: {merged}
"""
LINK = "    link: https://bids-specification.readthedocs.io/x.html\n"


@pytest.mark.parametrize(
    "number, merged, expected",
    [
        # YAML reads an unquoted full date as a date, not as text
        ("'001'", "2021-02-01", "pull_request_merged"),
        # and an unquoted number as a number: the page would be bep_98.md
        ("098", "2021-02", "number"),
    ],
)
def test_unquoted_values_are_caught(
    tmp_path, schema, number, merged, expected
):
    bep = BEP.format(number=number, merged=merged, link=LINK)
    messages = problems(tmp_path, schema, "beps/beps_completed.yml", bep)
    assert len(messages) == 1
    assert expected in messages[0]


def test_bep_needs_a_document_or_a_pull_request(tmp_path, schema):
    bep = BEP.format(number="'099'", merged="", link="")
    assert problems(tmp_path, schema, "beps/beps.yml", bep)
    bep += "    google_doc: https://docs.google.com/x\n"
    assert problems(tmp_path, schema, "beps/beps.yml", bep) == []


def test_broken_yaml_names_the_file(tmp_path, schema):
    messages = problems(tmp_path, schema, "grants.yml", "-   source: [")
    assert len(messages) == 1
    assert messages[0].startswith("grants.yml: not valid YAML")


def test_file_without_a_model_is_reported(tmp_path, schema):
    messages = problems(tmp_path, schema, "new.yml", "- a")
    assert validate_data.data_files(tmp_path) == ["new.yml"]
    assert len(messages) == 1
    assert "no model" in messages[0]


CONVERTER = """\
-   name: example
    repo_url: https://github.com/example/example
    status: active
    data_types:
    -   MRI
    distribution:
    -   name: {name}
{url}"""


@pytest.mark.parametrize(
    "name, url, valid",
    [
        ("pypi", "        url: https://pypi.org/project/example\n", True),
        ("pypi", "", False),
        ("github-releases", "", True),
    ],
)
def test_distribution_needs_a_url_key(tmp_path, schema, name, url, valid):
    converter = CONVERTER.format(name=name, url=url)
    messages = problems(tmp_path, schema, "tools/converters.yml", converter)
    assert (messages == []) is valid
    if not valid:
        assert any("url" in m for m in messages)


APP = """\
apps:
-   gh: owner/app
    status: active
    ci: gh
{extra}"""


def test_app_with_github_ci_needs_a_workflow(tmp_path, schema):
    assert problems(tmp_path, schema, "tools/apps.yml", APP.format(extra=""))
    assert not problems(
        tmp_path,
        schema,
        "tools/apps.yml",
        APP.format(extra="    workflow: test\n"),
    )

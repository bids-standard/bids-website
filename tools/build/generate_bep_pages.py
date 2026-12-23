"""Generate a page for each BEP based on its metadata."""

import csv

import ruamel.yaml
from bids_website.utils import root_dir
from jinja2 import Environment, FileSystemLoader, select_autoescape

yaml = ruamel.yaml.YAML()
yaml.indent(mapping=2, sequence=4, offset=2)

TEMPLATES_DIR = root_dir() / "templates"

WEBSITE_DATA_DIR = root_dir() / "data"


def return_jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(),
        lstrip_blocks=True,
        trim_blocks=True,
    )


def generate_bep_page(bep: dict, releases: dict[str, str]) -> None:
    env = return_jinja_env()
    template = env.get_template("bep_page_md.jinja")
    content = template.render(bep=bep, releases=releases)
    output_file = (
        root_dir() / "docs" / "extensions" / "beps" / f"bep_{bep['number']}.md"
    )
    output_file.parent.mkdir(exist_ok=True, parents=True)
    output_file.write_text(content)


# URL of each release of the specification that has one
with (WEBSITE_DATA_DIR / "timeline.csv").open() as f:
    RELEASES = {
        row["name"]: row["url"]
        for row in csv.DictReader(f)
        if row["type"] == "release" and row["url"] != "n/a"
    }

# merged and closed BEPs keep their page, so that it can be cited
for file in sorted((WEBSITE_DATA_DIR / "beps").glob("*.yml")):
    for bep in yaml.load(file):
        generate_bep_page(bep, RELEASES)

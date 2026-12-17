script used for checks in CI

- `validate_data.py` validates every YAML file under `data/` against the LinkML schema in `schema/website_data.yaml`.
  A file that no class of the schema describes fails, so add a class and list the file in `TARGETS` when adding one.
  It also runs as the `validate-data` pre-commit hook; to run it by hand: `pre-commit run validate-data --all-files`, or `pip install linkml ruamel.yaml` and `python tools/ci/validate_data.py`.

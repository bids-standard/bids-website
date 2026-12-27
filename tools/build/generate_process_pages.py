"""Prepare BEP process version inputs from existing local Git tags."""

from pathlib import Path

from mkdocs.config import load_config
from page_versions_hook import prepare_process_pages


def main():
    root = Path(__file__).resolve().parents[2]
    config = load_config(str(root / "mkdocs.yml"))
    files = prepare_process_pages(config)
    print(
        f"Prepared {len(files)} process version files in tmp/process-versions/"
    )


if __name__ == "__main__":
    main()

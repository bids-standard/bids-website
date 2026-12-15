"""Build versioned pages from local date tags without fetching."""

import json
import logging
import re
import subprocess
from datetime import date
from html import escape
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader
from mkdocs.exceptions import PluginError
from mkdocs.structure.files import File, Files, InclusionLevel
from mkdocs.utils import get_relative_url
from yaml import safe_load

_ROOT = Path(__file__).resolve().parents[2]
_PAGES = {}
_LOG = logging.getLogger("mkdocs.hooks.page_versions")
_MEMBER_TEMPLATES = Environment(
    loader=FileSystemLoader(_ROOT / "templates"),
    autoescape=True,
    lstrip_blocks=True,
    trim_blocks=True,
)


def _git(*args, optional=False):
    result = subprocess.run(
        ["git", *args],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode and not optional:
        raise PluginError(
            f"Page versions: git {' '.join(args)} failed: "
            f"{result.stderr.strip()}"
        )
    return result


def _releases(source, pattern, head):
    releases = []
    tags = _git("tag", "--list", pattern).stdout.splitlines()
    for tag in sorted(tags, reverse=True):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", tag):
            continue
        try:
            date.fromisoformat(tag)
        except ValueError:
            _LOG.warning("Skipping invalid release date: %s", tag)
            continue
        commit = _git(
            "rev-parse", f"refs/tags/{tag}^{{commit}}"
        ).stdout.strip()
        ancestor = _git(
            "merge-base", "--is-ancestor", commit, head, optional=True
        )
        if ancestor.returncode == 1:
            continue
        if ancestor.returncode:
            raise PluginError(
                f"Cannot check release ancestry for {tag}: "
                f"{ancestor.stderr.strip()}"
            )
        content = _git("show", f"{commit}:docs/{source}", optional=True)
        if content.returncode:
            _LOG.warning("Skipping %s: docs/%s is absent", tag, source)
            continue
        releases.append((tag, commit, content.stdout))
    return releases


def _expand_includes(raw, commit):
    def expand(match):
        indent, path = match.groups()
        included = _git("show", f"{commit}:{path}").stdout
        return "\n".join(
            indent + line for line in included.rstrip().splitlines()
        )

    expanded = re.sub(
        r'^([ \t]*)--8<-- "([^"\n]+)"[ \t]*$', expand, raw, flags=re.MULTILINE
    )

    def render_legacy_members(match):
        # The Jekyll archive stores its rosters directly under data/.
        path = f"data/{match[1]}.yml"
        groups = safe_load(_git("show", f"{commit}:{path}").stdout)
        template = _MEMBER_TEMPLATES.get_template("members_table_html.jinja")
        return "\n".join(template.render(include=group) for group in groups)

    return re.sub(
        r"^\{% include members_table\.html "
        r"members=site\.data\.([a-z_]+) %\}[ \t]*$",
        render_legacy_members,
        expanded,
        flags=re.MULTILINE,
    )


def _prepared_file(config, path, content, inclusion=InclusionLevel.UNDEFINED):
    output = _ROOT / "tmp" / "process-versions"
    destination = output / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists() or destination.read_text() != content:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, delete=False
        ) as pending:
            pending.write(content)
        Path(pending.name).replace(destination)
    file = File(
        path,
        str(output),
        config.site_dir,
        config.use_directory_urls,
        inclusion=inclusion,
    )
    file.generated_by = __file__
    return file


def prepare_process_pages(config):
    """Prepare the version inputs without rendering or serving the site."""
    files = Files(
        [
            File(
                source,
                config.docs_dir,
                config.site_dir,
                config.use_directory_urls,
            )
            for source in config["extra"].get("page_versions", {})
        ]
    )
    on_files(files, config)
    return [file for file in files if file.generated_by == __file__]


def on_files(files, config):
    _PAGES.clear()
    settings = config["extra"].get("page_versions", {})
    if not settings:
        return files
    head = _git("rev-parse", "HEAD").stdout.strip()
    for source, options in settings.items():
        if not isinstance(options, dict):
            raise PluginError(
                f"page_versions.{source} must contain a tag_pattern setting"
            )
        pattern = options.get("tag_pattern", "????-??-??")
        if not isinstance(pattern, str):
            raise PluginError(
                f"page_versions.{source}.tag_pattern must be a string"
            )
        current = files.get_file_from_path(source)
        if current is None:
            raise PluginError(f"Versioned page does not exist: {source}")
        raw = Path(current.abs_src_path).read_text()
        committed = _git("show", f"{head}:docs/{source}", optional=True)
        dirty = committed.returncode != 0 or raw != committed.stdout
        display = head[:8] + (" · working copy" if dirty else "")
        entries = [
            {
                "id": "current",
                "label": f"Current · {display}",
                "display_ref": display,
                "commit": head,
                "tag": None,
                "working_copy": dirty,
                "file": current,
                "source": raw,
            }
        ]
        stem = source.removesuffix(".md")
        releases = _releases(source, pattern, head)
        if not releases:
            _LOG.info(
                "No eligible local date tags for %s; showing current checkout",
                source,
            )
        for tag, commit, content in releases:
            archive = _prepared_file(
                config,
                f"{stem}-version-{tag}.md",
                _expand_includes(content, commit),
                inclusion=InclusionLevel.NOT_IN_NAV,
            )
            files.append(archive)
            entries.append(
                {
                    "id": tag,
                    "label": tag,
                    "display_ref": tag,
                    "commit": commit,
                    "tag": tag,
                    "working_copy": False,
                    "file": archive,
                    "source": content,
                }
            )
        for newer, older in pairwise(entries[1:]):
            newer["unchanged"] = newer["source"] == older["source"]
        comparison = _prepared_file(
            config,
            f"{stem}-compare.md",
            "# Compare versions\n",
            inclusion=InclusionLevel.NOT_IN_NAV,
        )
        files.append(comparison)
        manifest_path = f"{stem}-versions.json"
        repo = config["repo_url"].split("/tree/", 1)[0].rstrip("/")
        versions = []
        for entry in entries:
            commit = entry["commit"]
            entry["commit_url"] = f"{repo}/commit/{commit}"
            entry["source_url"] = (
                f"{repo}/blob/{commit}/docs/{quote(source, safe='/')}"
            )
            versions.append(
                {key: value for key, value in entry.items() if key != "file"}
                | {"url": get_relative_url(entry["file"].url, comparison.url)}
            )
        manifest = _prepared_file(
            config,
            manifest_path,
            json.dumps(
                {"path": source, "versions": versions}, ensure_ascii=False
            ),
        )
        files.append(manifest)
        for entry in entries:
            _PAGES[entry["file"].src_uri] = (
                entries,
                comparison,
                manifest,
                entry,
            )
        _PAGES[comparison.src_uri] = (entries, comparison, manifest, None)
    return files


def on_page_content(html, page, config, files):  # noqa: ARG001
    if page.file.src_uri not in _PAGES:
        return html
    entries, comparison, manifest, reading = _PAGES[page.file.src_uri]

    def url(file):
        return escape(get_relative_url(file.url, page.file.url), quote=True)

    selected = reading or entries[0]
    target = (
        reading
        if reading and reading["id"] != "current"
        else next(
            (entry for entry in entries[1:] if not entry.get("unchanged")),
            entries[0],
        )
    )
    reader_options = "".join(
        f'<option value="{url(entry["file"])}"'
        f"{' hidden' if entry.get('unchanged') else ''}"
        f"{' selected' if entry is selected else ''}>"
        f"{escape(entry['label'])}</option>"
        for entry in entries
    )
    pickers = []
    for name, label, active in (
        ("base", "Baseline version", "current"),
        ("compare", "Comparison version", target["id"]),
    ):
        options = "".join(
            f'<option value="{escape(entry["id"], quote=True)}"'
            f"{' hidden' if entry.get('unchanged') else ''}"
            f"{' selected' if entry['id'] == active else ''}>"
            f"{escape(entry['label'])}</option>"
            for entry in entries
        )
        pickers.append(
            f'<select name="{name}" aria-label="{label}">{options}</select>'
        )
    read_hidden = " hidden" if reading is None else ""
    compare_hidden = " hidden" if reading is not None else ""
    controls = (
        f"<div data-version-reading{read_hidden}><label>Version "
        '<select data-read-version aria-label="Read version">'
        f"{reader_options}</select></label> "
        '<button type="button" class="md-button" data-open-comparison>'
        "Compare…</button></div>"
        '<form class="page-comparison-controls" data-page-compare '
        'method="get" '
        f'action="{url(comparison)}"'
        f"{compare_hidden}>{' '.join(pickers)} "
        '<button class="md-button" type="submit">Compare</button>'
    )
    if reading is not None:
        controls += (
            '<button type="button" class="md-button" data-cancel-comparison>'
            "Cancel</button>"
        )
    controls += "</form>"
    if reading is not None:
        if reading["tag"]:
            controls += (
                f'<p role="note">Reading {escape(reading["tag"])}. '
                f'<a href="{url(entries[0]["file"])}">'
                "Read the current version</a>.</p>"
            )
        controls += (
            f'<p><a href="{escape(selected["source_url"], quote=True)}">'
            "Source</a> · "
            f'<a href="{escape(selected["commit_url"], quote=True)}">Commit '
            f"{selected['commit'][:8]}</a></p>"
        )
    widget = (
        '<details class="page-versions">'
        '<summary aria-label="Choose a version or compare versions" '
        'title="Choose a version or compare versions"><span>Version · </span>'
        '<span class="page-version-ref">'
        f"{escape(selected['display_ref'])}</span>"
        '</summary><div class="page-versions-panel">'
        f'<nav aria-label="Page versions">{controls}</nav></div></details>'
    )
    if reading is None:
        widget = (
            f'<div class="page-versions-with-exit">{widget}'
            '<a class="page-versions-exit" aria-label="Exit comparison" '
            f'title="Exit comparison" href="{url(entries[0]["file"])}">'
            '<span aria-hidden="true">&times;</span></a></div>'
        )
    heading = re.search(
        r"<h1\b[^>]*>.*?</h1\s*>", html, flags=re.IGNORECASE | re.DOTALL
    )
    if heading:
        title_row = (
            f'<div class="page-title-row">{heading.group()}{widget}</div>'
        )
        html = html[: heading.start()] + title_row + html[heading.end() :]
    else:
        html = widget + html
    if reading is None:
        html += (
            f'<div data-comparison-output data-manifest="{url(manifest)}">'
            '<p role="status">Loading comparison…</p></div>'
        )
    return html


def on_serve(server, config, builder):  # noqa: ARG001
    """Rebuild when local tags, packed refs, or the current commit change."""
    if config["extra"].get("page_versions"):
        git_dir = Path(_git("rev-parse", "--absolute-git-dir").stdout.strip())
        server.watch(str(git_dir), recursive=False)
        refs = git_dir / "refs"
        if refs.is_dir():
            server.watch(str(refs))
    return server

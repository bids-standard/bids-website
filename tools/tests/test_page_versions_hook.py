"""Exercise local date tags using isolated Git repositories."""

import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from mkdocs.config.defaults import MkDocsConfig
from mkdocs.exceptions import PluginError
from mkdocs.structure.files import File, Files

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_versions_hook", ROOT / "tools/build/page_versions_hook.py"
)
hook = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hook)
SOURCE = "extensions/process.md"


class PageVersionsTest(unittest.TestCase):
    """Verify discovery, archived sources, navigation, and tag watching."""

    def setUp(self):
        """Create a standalone repository with one committed process page."""
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.git("init", "-b", "main")
        self.page = self.root / "docs" / SOURCE
        self.page.parent.mkdir(parents=True)
        self.page.write_text(
            "# BEP process\n\n## Start\n\nOriginal wording.\n"
        )
        self.commit("Initial process")
        self.head = self.git("rev-parse", "HEAD")
        self.root_patch = patch.object(hook, "_ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.config = MkDocsConfig()
        self.config.load_dict(
            {
                "site_name": "Test",
                "docs_dir": str(self.root / "docs"),
                "site_dir": str(self.root / "site"),
                "repo_url": "https://github.com/example/site/tree/main",
                "use_directory_urls": False,
                "extra": {
                    "page_versions": {SOURCE: {"tag_pattern": "????-??-??"}}
                },
            }
        )
        errors, _ = self.config.validate()
        self.assertFalse(errors)
        self.config.plugins._current_plugin = "page_versions_hook"

    def git(self, *args):
        """Run Git only in the temporary fixture repository."""
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=Version Test",
                "-c",
                "user.email=versions@example.test",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "tag.gpgsign=false",
                *args,
            ],
            cwd=self.root,
            text=True,
            stderr=subprocess.PIPE,
        ).strip()

    def commit(self, message):
        """Commit fixture changes without depending on global Git identity."""
        self.git("add", ".")
        self.git("commit", "-m", message)

    def build(self):
        """Run the hook against a fresh MkDocs file collection."""
        files = Files(
            [
                File(
                    SOURCE,
                    str(self.root / "docs"),
                    self.config.site_dir,
                    False,
                )
            ]
        )
        hook.on_files(files, self.config)
        return files

    def manifest(self, files):
        """Read the generated release metadata."""
        return json.loads(
            files.get_file_from_path(
                "extensions/process-versions.json"
            ).content_string
        )

    def test_no_date_tags_keeps_current_readable(self):
        """Keep current readable when no date release exists."""
        self.git("tag", "2025-02")
        self.git("tag", "v2026-01-01")
        self.config["extra"]["page_versions"][SOURCE]["tag_pattern"] = "*"
        files = self.build()
        data = self.manifest(files)
        self.assertEqual(len(files), 3)
        self.assertEqual(len(data["versions"]), 1)
        self.assertEqual(data["versions"][0]["commit"], self.head)
        self.assertFalse(data["versions"][0]["working_copy"])

    def test_local_tags_sorted_and_annotated_tags_peeled(self):
        """Discover local tags and peel annotated tags to their commits."""
        self.git("tag", "-a", "2026-01-02", "-m", "Approved process")
        self.git("tag", "2026-01-01")
        files = self.build()
        versions = self.manifest(files)["versions"]
        self.assertEqual(
            [entry["id"] for entry in versions],
            ["current", "2026-01-02", "2026-01-01"],
        )
        self.assertEqual(len(files), 5)
        self.assertEqual(versions[0]["commit"], versions[1]["commit"])
        self.assertNotEqual(
            self.git("rev-parse", "refs/tags/2026-01-02"),
            versions[1]["commit"],
        )
        self.assertTrue(
            versions[1]["commit_url"].endswith("/commit/" + self.head)
        )
        self.assertIn(
            "/blob/" + self.head + "/docs/", versions[1]["source_url"]
        )
        self.assertEqual(versions[1]["url"], "process-version-2026-01-02.html")
        self.assertIn("Original wording", versions[1]["source"])

    def test_rebuild_sees_new_unpushed_tag(self):
        """Refresh discovery after local tag creation and deletion."""
        self.assertEqual(len(self.manifest(self.build())["versions"]), 1)
        self.git("tag", "2026-03-01")
        self.assertEqual(len(self.manifest(self.build())["versions"]), 2)
        self.git("tag", "-d", "2026-03-01")
        self.assertEqual(len(self.manifest(self.build())["versions"]), 1)

    def test_dropdowns_hide_tags_without_page_changes(self):
        """Hide duplicate snapshots while keeping their archive links valid."""
        self.git("tag", "2026-01-01")
        self.page.write_text("# BEP process\n\nUpdated wording.\n")
        self.commit("Update process")
        self.git("tag", "2026-01-02")
        (self.root / "README.md").write_text("Unrelated change\n")
        self.commit("Update README")
        self.git("tag", "2026-01-03")
        files = self.build()
        file = files.get_file_from_path(SOURCE)
        html = hook.on_page_content(
            "<h1>Process</h1>", SimpleNamespace(file=file), self.config, files
        )
        self.assertIn('value="process-version-2026-01-03.html" hidden', html)
        self.assertEqual(html.count('value="2026-01-03" hidden'), 2)
        self.assertIn('value="2026-01-02" selected', html)
        self.assertIn('value="2026-01-01">', html)
        archive = "extensions/process-version-2026-01-03.md"
        self.assertIsNotNone(files.get_file_from_path(archive))
        unchanged = self.manifest(files)["versions"][1]
        self.assertEqual(unchanged["id"], "2026-01-03")
        self.assertTrue(unchanged["unchanged"])

    def test_output_grows_per_release_not_per_pair(self):
        """Emit one archive per release and a shared comparison page."""
        for day in range(1, 13):
            self.git("tag", f"2026-01-{day:02}")
        files = self.build()
        self.assertEqual(len(files), 15)
        self.assertEqual(len(self.manifest(files)["versions"]), 13)
        comparisons = [file for file in files if "-compare.md" in file.src_uri]
        self.assertEqual(len(comparisons), 1)

    def test_prepare_writes_inputs_without_building_site(self):
        """Prepare Markdown and metadata without rendering the website."""
        self.git("tag", "2026-01-01")
        files = hook.prepare_process_pages(self.config)
        self.assertEqual(len(files), 3)
        self.assertFalse(Path(self.config.site_dir).exists())
        for file in files:
            path = Path(file.abs_src_path)
            self.assertTrue(path.is_file())
            self.assertTrue(
                path.is_relative_to(self.root / "tmp/process-versions")
            )
            self.assertIn(path.suffix, (".md", ".json"))

    def test_prepare_reuses_unchanged_inputs_and_refreshes_manifest(self):
        """Keep repeated preparation stable and exclude deleted tags."""
        self.git("tag", "2026-01-01")
        files = hook.prepare_process_pages(self.config)
        timestamps = {
            file.abs_src_path: Path(file.abs_src_path).stat().st_mtime_ns
            for file in files
        }
        hook.prepare_process_pages(self.config)
        for path, timestamp in timestamps.items():
            self.assertEqual(Path(path).stat().st_mtime_ns, timestamp)
        self.git("tag", "-d", "2026-01-01")
        hook.prepare_process_pages(self.config)
        files = self.build()
        self.assertEqual(len(self.manifest(files)["versions"]), 1)
        self.assertIsNone(
            files.get_file_from_path(
                "extensions/process-version-2026-01-01.md"
            )
        )

    def test_invalid_dates_and_other_branches_skipped(self):
        """Exclude invalid dates and releases outside the current history."""
        self.git("tag", "2026-02-30")
        self.git("checkout", "-b", "other")
        self.page.write_text("# Another branch\n")
        self.commit("Other process")
        self.git("tag", "2026-12-01")
        self.git("checkout", "main")
        with self.assertLogs(
            "mkdocs.hooks.page_versions", level="WARNING"
        ) as logs:
            data = self.manifest(self.build())
        self.assertIn("invalid release date", " ".join(logs.output))
        self.assertEqual(len(data["versions"]), 1)

    def test_tag_before_page_existed_skipped(self):
        """Skip tags that do not contain the opted-in document."""
        self.git("rm", "docs/" + SOURCE)
        self.git("commit", "-m", "Remove page")
        self.git("tag", "2026-01-01")
        self.page.parent.mkdir(parents=True, exist_ok=True)
        self.page.write_text("# Reintroduced page\n")
        self.commit("Restore page")
        with self.assertLogs(
            "mkdocs.hooks.page_versions", level="WARNING"
        ) as logs:
            data = self.manifest(self.build())
        self.assertIn("is absent", " ".join(logs.output))
        self.assertEqual(len(data["versions"]), 1)

    def test_working_copy_distinguished_from_commit(self):
        """Keep uncommitted text separate from tagged content."""
        self.git("tag", "2026-01-01")
        self.page.write_text("# BEP process\n\nUncommitted change.\n")
        versions = self.manifest(self.build())["versions"]
        self.assertTrue(versions[0]["working_copy"])
        self.assertIn("working copy", versions[0]["display_ref"])
        self.assertIn("Uncommitted change", versions[0]["source"])
        self.assertFalse(versions[1]["working_copy"])
        self.assertIn("Original wording", versions[1]["source"])

    def test_historical_include_reads_same_commit(self):
        """Expand archived includes using the archived commit."""
        template = self.root / "template.yml"
        template.write_text("name: old\n")
        self.page.write_text(
            "# BEP process\n\n    ```yaml\n"
            '    --8<-- "template.yml"\n    ```\n'
        )
        self.commit("Include template")
        self.git("tag", "2026-01-01")
        template.write_text("name: new\n")
        self.commit("Update template")
        archive = self.build().get_file_from_path(
            "extensions/process-version-2026-01-01.md"
        )
        self.assertIn("    name: old", archive.content_string)
        self.assertNotIn("name: new", archive.content_string)

    def test_missing_historical_include_fails_clearly(self):
        """Report a missing include rather than publish incomplete history."""
        self.page.write_text('# BEP process\n\n--8<-- "missing.yml"\n')
        self.commit("Broken historical include")
        self.git("tag", "2026-01-01")
        with self.assertRaisesRegex(PluginError, "missing.yml"):
            self.build()

    def test_legacy_member_table_uses_tagged_data(self):
        """Render the historical roster and retain the original diff source."""
        roster = self.root / "data/steering.yml"
        roster.parent.mkdir()
        roster.write_text(
            "- members:\n  - name: Past & Present\n    git: past\n"
        )
        include = "{% include members_table.html members=site.data.steering %}"
        self.page.write_text(f"# BEP process\n\n{include}\n")
        self.commit("Add legacy member table")
        self.git("tag", "2026-01-01")
        roster.write_text("- members:\n  - name: New member\n    git: new\n")
        self.commit("Update members")

        files = self.build()
        archive = files.get_file_from_path(
            "extensions/process-version-2026-01-01.md"
        ).content_string
        self.assertIn("<b>Past &amp; Present</b>", archive)
        self.assertNotIn("New member", archive)
        self.assertNotIn(include, archive)
        self.assertIn(include, self.manifest(files)["versions"][1]["source"])

    def test_reading_and_comparison_controls(self):
        """Keep normal-size version controls beside the original heading."""
        self.git("tag", "2026-01-01")
        files = self.build()
        for file in files:
            if not file.src_uri.endswith(".md"):
                continue
            html = hook.on_page_content(
                "<h1>Process</h1>",
                SimpleNamespace(file=file),
                self.config,
                files,
            )
            with self.subTest(page=file.src_uri):
                self.assertIn(
                    '<div class="page-title-row"><h1>Process</h1>', html
                )
                self.assertIn('<details class="page-versions">', html)
                self.assertNotIn('<details class="page-versions" open', html)
                self.assertIn('aria-label="Read version"', html)
                self.assertIn('aria-label="Baseline version"', html)
                self.assertIn('aria-label="Comparison version"', html)
                self.assertIn('type="submit">Compare</button>', html)
                if file.src_uri.endswith("-compare.md"):
                    self.assertIn("data-comparison-output", html)
                    self.assertIn(
                        '</details><a class="page-versions-exit" '
                        'aria-label="Exit comparison" title="Exit comparison" '
                        'href="process.html">'
                        '<span aria-hidden="true">&times;</span>',
                        html,
                    )
                else:
                    self.assertNotIn("page-versions-exit", html)
                    self.assertIn('action="process-compare.html" hidden', html)
                    self.assertIn("data-read-version", html)
                    self.assertIn("data-open-comparison", html)
                    self.assertIn(">Commit " + self.head[:8], html)
        other = SimpleNamespace(file=SimpleNamespace(src_uri="index.md"))
        self.assertEqual(
            hook.on_page_content("unchanged", other, self.config, files),
            "unchanged",
        )

    def test_inline_badge_preserves_heading_markup(self):
        """Preserve heading links and keep dropdowns outside the h1."""
        files = self.build()
        file = files.get_file_from_path(SOURCE)
        heading = (
            '<h1 id="process">BEP <em>Process</em>'
            '<a href="#process">¶</a></h1>'
        )
        html = hook.on_page_content(
            heading + "<p>Document body</p>",
            SimpleNamespace(file=file),
            self.config,
            files,
        )
        self.assertIn(
            '<div class="page-title-row">'
            + heading
            + '<details class="page-versions">',
            html,
        )
        self.assertEqual(html.count(heading), 1)
        self.assertIn("</details></div><p>Document body</p>", html)

    def test_badge_without_heading_keeps_body(self):
        """Keep pages without explicit headings readable."""
        files = self.build()
        file = files.get_file_from_path(SOURCE)
        html = hook.on_page_content(
            "<p>Document body</p>",
            SimpleNamespace(file=file),
            self.config,
            files,
        )
        self.assertTrue(html.startswith('<details class="page-versions">'))
        self.assertTrue(html.endswith("<p>Document body</p>"))
        self.assertNotIn("page-title-row", html)

    def test_tag_watch_does_not_watch_objects_recursively(self):
        """Watch reference changes without recursively watching Git objects."""
        server = SimpleNamespace(watch=Mock())
        self.assertIs(hook.on_serve(server, self.config, None), server)
        server.watch.assert_any_call(str(self.root / ".git"), recursive=False)
        server.watch.assert_any_call(str(self.root / ".git" / "refs"))


if __name__ == "__main__":
    unittest.main()

# BEP process versioning plan

Use date tags such as `v2026-01-01`. Local builds discover unpushed tags,
generate a rendered process page per release, and store release metadata
outside `mkdocs.yml`. The browser renders the selected comparison. RTD tag
fetching and publication automation remain the next phase.

## Desired outcomes and current behavior

| Outcome                                             | Current behavior                                                               | Status              |
| --------------------------------------------------- | ------------------------------------------------------------------------------ | ------------------- |
| Discover dated releases automatically               | Shared hook discovers valid local date tags in the current history             | Implemented locally |
| Render every eligible release plus current checkout | One archive per tag, one manifest, one comparison page                         | Implemented locally |
| Default to current hash and latest dated release    | Both remain available even at the same commit                                  | Implemented locally |
| Read one version using a single dropdown            | Selector opens the normal rendered document                                    | Implemented locally |
| Compare selected versions in Split/Unified mode     | Browser renders the chosen source pair with inline highlighting                | Implemented locally |
| Link tags to exact commits                          | Manifest and UI contain full SHA source/commit links                           | Implemented locally |
| Refresh after local tagging                         | Serve hook watches loose/packed Git refs and working-copy files                | Implemented locally |
| Publish newly pushed tags through RTD               | Checkout fetching, rebuild rules, and shallow-clone handling need verification | Planned             |

## Local operation

```sh
git tag -a v2026-11-27 -m "BEP process update"
make build-process-versions
```

`make build-process-versions` prepares Markdown and metadata in
`tmp/process-versions/` from local Git data. MkDocs consumes those inputs
when rendering the site. `make update` includes `update_process_pages`,
which runs after `update_tags` fetches all tags from origin. To fetch tags
alone, run `make update_tags`.

Preview separately with `.venv/bin/mkdocs serve -a localhost:8000`; the
preview watches local tag and page changes. Operational examples and test
commands are in `tools/README.md`.

## Build design

1.  Use `update_tags` for `git fetch origin --tags`. Verify the authenticated
    remote and sufficient checkout history on RTD, including shallow clones.
    A failed fetch stops `update_process_pages`.

1.  Keep the existing `pre_build: make update` step. During the subsequent
    MkDocs build, use the shared version hook to discover local date tags.
    Local previews and GitHub Pages builds use the same generator.

1.  Validate real calendar dates and select eligible tags reachable from the
    build commit that contain `docs/extensions/process.md`. Sort by the date
    in the tag name. Initially reserve `vYYYY-MM-DD` for BEP process releases;
    multiple releases per day need a suffix convention.

1.  Resolve each tag to its full commit SHA, including annotated tags, using
    `git rev-parse 'refs/tags/<tag>^{commit}'`. Read historical Markdown and
    included files from that commit without switching the working checkout.

1.  Generate each archive page and a manifest containing the tag, commit SHA,
    page URL, source URL, and commit URL. Include the current checkout as well.
    A PR URL requires a recorded association or a GitHub lookup; a tag alone
    does not establish which PR introduced a change.

1.  Publish these artifacts together in one RTD site build. The browser reads
    the generated pages and metadata. Individual RTD versions per date tag
    are not required for the in-page picker.

RTD recommends `post_checkout` for extra Git fetches:
[Build process customization](https://docs.readthedocs.com/platform/stable/build-customization.html).
Tag push rebuild behavior must also be checked against the project's
[automation rules](https://docs.readthedocs.com/platform/stable/automation-rules.html).

## Reading and comparison behavior

-   Keep the normal current document as the default reading view. Identify
    uncommitted local page edits as a working copy.

-   Show the compact version badge beside the heading. Clicking it exposes a
    single version selector for reading. Compare reveals baseline and
    comparison selectors plus the Compare button.

-   Default comparison to the current hash and latest dated release. Keep
    both selectable when they resolve to the same commit; identical content
    shows no changes. Older discovered releases remain available.

-   With no eligible release, keep the current document readable and report
    the absence of matching local release tags in the build log.

-   Store each source version once and compute the selected comparison in
    the browser, preserving Split/Unified styling and the exit action.

## Implementation checklist

1.  [x] Add local date-tag discovery, full SHA resolution, and a small
    page/pattern setting.

1.  [x] Generate archive pages and metadata with Source and Commit links.

1.  [x] Add single-version reading and browser-rendered comparisons.

1.  [x] Add local preparation and loose/packed tag watching for MkDocs previews.

1.  [x] Include `update_process_pages` in `update`, after `update_tags`.

1.  [ ] Add PR links when a verified association is available.

1.  [ ] Review RTD checkout, installation, `make update`, build, and publication
    before changing automation. Verify credentials, shallow clones, release
    triggers, first/repeated builds, failures, and recovery.

1.  [ ] Complete visual checks at narrow/wide widths and RTD preview testing.
    Local Git fixtures cover missing/invalid tags, missing files, annotated
    tags, unrelated branches, identical commits, and working-copy changes.

## Release example

For later RTD publication, after committing the approved process change:

```sh
git tag v2026-11-27
git push origin v2026-11-27
```

The planned build discovers the release without a version-list edit.

## Configuration and implementation locations

-   `mkdocs.yml`: `extra.page_versions`, currently lines 267–271. The page is
    selected through its `tag_pattern` setting; individual tags need no edits.

-   `.readthedocs.yaml`: checkout preparation and existing `pre_build` step.

-   `tools/build/page_versions_hook.py`: discovery, metadata, rendered
    archives, badge labels, and comparison controls.

-   `docs/javascripts/page-versions.js`: reading and comparison interactions.

-   `.github/workflows/deploy.yml`: existing GitHub Pages build, which must
    continue to use the shared generator.

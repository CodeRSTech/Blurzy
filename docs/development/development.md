# Development

## Tests

Install the development extra as described in [Getting started](../getting-started.md).
From the repository root, run:

```console
python -m pytest -q
```

On headless Linux, use:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

The CI workflow installs Qt's native EGL, OpenGL, and PulseAudio libraries and
checks real Qt imports before running pytest. Without those libraries, the
optional-dependency stubs can hide an import failure and pytest-qt can report
that PySide6 has no `QtGui` attribute.

For focused iteration:

```console
python -m pytest tests/domain tests/shared -q
```

Tests mirror the source layers. Some optional dependencies use lightweight
stubs; video worker integration tests are skipped unless
`BLURZY_TEST_VIDEO_PATH` points to suitable local media. Model-inference tests
may require model weights and compatible hardware. The default suite does not
require downloading model weights.

### Qt UI state transitions

Cover both the initial and resulting widget states in UI regression tests.
In particular, `QStackedLayout.StackAll` leaves its child widgets visible;
`setCurrentWidget()` raises a widget but does not hide the others. An empty
preview overlay can therefore remain over a loaded video unless its visibility
is changed explicitly. This escaped earlier coverage because the test checked
the empty-state button but did not load a frame and assert that the overlay
disappeared.

For visual changes, run the relevant Qt tests and inspect the affected empty and
populated states in the application at the target window size. Check for
overlapping text, clipped controls, and overlays that remain after a state
change.

For annotation rendering, exercise ordinary as well as selected boxes with
low-resolution and 4K frames at the same canvas size. Previously, width-scaling
tests covered the Qt selection pens while ordinary outlines and captions were
still rasterized into the source frame and shrank with it. Live preview now
paints both in the Qt overlay. Pixel-level checks verify that changing source
resolution does not change visible outline weight.

## Package builds

```console
python -m pip install -e ".[dist]"
python -m build
```

### Versioning and changelog

Version maintenance is required alongside user-visible changes. Follow the
[contributor versioning policy](https://github.com/CodeRSTech/Blurzy/blob/master/CONTRIBUTING.md#versioning-and-changelog):
record changes under Unreleased, then choose a major/minor/patch update from the
accumulated behavior changes. Earlier incomplete versioning is preserved as
historical context in the 1.1.0 changelog entry, not continued as a workflow.

An application-version update must coordinate `pyproject.toml`,
`src/app/shared/distribution.py` (Qt/bundled metadata), the dated
`CHANGELOG.md` heading, and the current-version label in `website/index.html`.
Project/layer `format_version` values describe serialization schemas and must
not change solely because the application version changes. Recorded example
environments keep their original versions.

Run the consistency check:

```console
python -m pytest tests/shared/test_distribution.py -q
```

Check README issue statuses, getting-started instructions, affected architecture
pages, and source docstrings as part of the same update. For visible UI changes,
refresh the homepage's real application screenshot as well. Installed package
metadata can lag behind an edited source version until reinstallation; a
version edit alone does not publish a release.

## Documentation and homepage

Documentation uses MkDocs with **Material**, including dark and light modes. Install the
documentation tools separately; this does not install the desktop/ML stack:

```console
python -m pip install -r requirements-docs.txt
python -m mkdocs serve
```

Open the URL printed by MkDocs for the documentation preview. To build and
preview the complete Pages artifact, including the project homepage:

```console
python -m mkdocs build --strict
cp website/index.html site/index.html
cp docs/assets/icon.ico site/favicon.ico
python -m http.server --directory site 8000
```

Zensical can also read the same `mkdocs.yml` while migration compatibility is
evaluated:

```console
zensical build
zensical serve
```

Keep MkDocs as the production build until Zensical support for the custom
`hooks`-based API generation and all used plugins is confirmed. Zensical builds
may overwrite `site/docs`; run MkDocs afterward to restore the production
artifact.

Visit `http://localhost:8000/` for the homepage and
`http://localhost:8000/docs/` for the documentation.

The homepage references its approved application capture using a relative
`docs/assets/screenshots/` URL, so it works under the project's `/Blurzy/` Pages
prefix as well as in the local combined preview. Keep screenshots in that
authored asset directory, not generated `site/` output. After replacing one,
check the actual image at desktop and narrow widths and update its alt text if
the workflow shown changes. Review captures for private paths or personal data
before publishing.

For architecture explanations, asset locations, diagram formats, and real
input/output examples, follow [Writing architecture guides](architecture-documentation.md).
Component illustrations are D2 sources with light/dark SVG renders produced by
`python scripts/render_diagrams.py`; architecture pages do not use Mermaid.

The published layout is:

- `https://CodeRSTech.github.io/Blurzy/`: project homepage,
  maintained in `../../website/index.html`.
- `https://CodeRSTech.github.io/Blurzy/docs/`: generated
  documentation from `..`, configured by `../../mkdocs.yml`.

The Pages workflow builds the site on pushes and pull requests, but only
deploys pushes to `master` or manual runs on `master`. In the repository's
**Settings → Pages → Build and deployment**, select **GitHub Actions** as
the source before the first deployment. Generated files in `../../site` are build
artifacts and are not committed.

### Reference authoring

Reference documentation has two complementary parts:

- **Architecture guides** in `docs/architecture/` are beginner-friendly, visual
  explanations of workflows and collaboration, including
  ownership rules, lifecycle notes, and diagrams. Keep the `Source:` line
  pointing to the corresponding source package, using a page-relative path or
  repository-relative `src/app/...` path; the build adds its API link.
- **API pages** under `reference/api/` are generated in memory from every Python
  module and package in `../../src/app`. Edit signatures, annotations, and docstrings
  in source, not generated Markdown. New, renamed, and removed modules update
  the inventory and navigation automatically.

The hook in `../../scripts/docs_reference.py` uses MkDocs' virtual file API and
mkdocstrings' static Python handler. Builds do not import the application or
install Qt/ML dependencies. `python -m mkdocs serve` watches `../../src/app` as well
as the documentation. Before submitting documentation-tooling changes, run:

```bash
python -m unittest discover -s tests -p "test_docs_reference.py"
python -m mkdocs build --strict
```

The Pages workflow runs both.

The **Architecture** menu starts with Overview and includes authored guides
grouped by their directories. **API reference** starts directly at application,
domain, infrastructure, shared, and UI packages. Package titles open their
index pages without extra Overview links.

Public defining-module members appear even without docstrings. Module-level
runtime wiring (including loggers), private names, imported members, and
inherited Qt APIs are omitted; public constants and type aliases remain.
Package re-exports link to their defining modules. Constructors remain visible.
Explicit member inclusions/exclusions belong in `MEMBER_EXCEPTIONS` and
`MEMBER_EXCLUSIONS` in the hook; an explicit
`::: app.module.Class` directive in a handwritten page can document a selected
private method when needed.

Write Google-style `Args:`, `Returns:`, `Raises:`, and `Attributes:` sections
where useful. Use Markdown backticks for inline code and fenced blocks for
examples. Generation does not check prose against behavior: lifecycle
guarantees, signal flows, and design decisions still need human maintenance.
Missing docstrings do not fail the build, and existing docstrings can be
improved incrementally.

See [Reference documentation](reference-documentation.md) for the
source-to-page pipeline, complete examples, selection rules, and troubleshooting.

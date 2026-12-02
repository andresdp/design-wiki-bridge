---
type: contributor and release workflow
title: Development, Documentation, and Release Workflow
description: A practical guide to contributing to Requests, validating changes, building documentation, packaging distributions, and publishing releases. It also records the project’s review, compatibility, and security-release expectations.
tags: [contributing, testing, documentation, packaging, release]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-949b2d145361167757dda368
    resource: repo://.github/SECURITY.md
  - id: openwiki-source-2ab88915e37908e92fe8ef01
    resource: repo://.github/workflows/lint.yml
  - id: openwiki-source-f2608d0d515da097485b6ec5
    resource: repo://.github/workflows/publish.yml
  - id: openwiki-source-9ea562540d0fd9d05cb18a3e
    resource: repo://.github/workflows/run-tests.yml
  - id: openwiki-source-4d1645cb6317345817452838
    resource: repo://.pre-commit-config.yaml
  - id: openwiki-source-6e09e0d9c31ea84dca1d9414
    resource: repo://.readthedocs.yaml
  - id: openwiki-source-dad50edcedb8a8caaa11838b
    resource: repo://docs/community/release-process.rst
  - id: openwiki-source-52c74111faf5c6e27707e52a
    resource: repo://docs/conf.py
  - id: openwiki-source-3d0184a5939cb5f130012ffc
    resource: repo://docs/dev/contributing.rst
  - id: openwiki-source-0aa52147000f2fcfd21cd967
    resource: repo://docs/requirements.txt
  - id: openwiki-source-012f2c78e3b1446dfc35803f
    resource: repo://Makefile
  - id: openwiki-source-140abf15242885583cc66fba
    resource: repo://MANIFEST.in
  - id: openwiki-source-05ccef8d4cf1698187f20464
    resource: repo://pyproject.toml
  - id: openwiki-source-9fe3a610596da7b7f2c71115
    resource: repo://setup.py
  - id: openwiki-source-3696140ebb0e2fd11ea3d344
    resource: repo://src/requests/__version__.py
  - id: openwiki-source-ccd2623ea7a88d6abc2d9b5a
    resource: repo://tox.ini
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Development, Documentation, and Release Workflow

Requests uses a small, explicit contributor loop: get early feedback, add a
regression or feature test, implement the change, run the complete suite and
formatting checks, then open a pull request against `main`. Contributions are
reviewed before merge, and maintainers decide whether a change fits the
project. The [contributor guide](../../docs/dev/contributing.rst) asks authors
to search existing issues before reporting bugs and to include a reproducible
example, expected result, actual result, Requests version, installation method,
and (for failures) the complete traceback. Questions belong on Stack Overflow,
not the issue tracker; the project is in a perpetual feature freeze.

```mermaid
flowchart TD
    A["Fork and run the existing tests"] --> B["Add a failing focused test"]
    B --> C["Implement the change"]
    C --> D["Run tests and local checks"]
    D --> E{"Checks pass"}
    E -->|No| C
    E -->|Yes| F["Open a pull request against main"]
    F --> G["Code review and maintainer suitability decision"]
    G --> H["Merge"]
```

This diagram summarizes the repository’s documented contribution loop; review and
maintainer suitability remain human decisions.

## Local validation and CI gates

Install the development dependencies with:

```console
make init
```

That target runs `python -m pip install -r requirements-dev.txt`; the requirements
install the package with the `socks` extra and provide pytest, coverage,
`pytest-httpbin`, `httpbin`, `trustme`, and `wheel`. The normal local test entry
point is:

```console
make test
```

It runs `python -m pytest tests`. Pytest is configured in `pyproject.toml` to
collect `tests`, require pytest 6.2 or newer, run doctests through
`--doctest-modules`, and use normalized whitespace and ellipsis doctest flags.
For the CI-shaped run, use `make ci`, which adds `--junitxml=report.xml`.
`tox` provides an alternative matrix for Python 3.9 through 3.14, with both the
default dependency set and `use_chardet_on_py3`; its environments install
`requirements-dev.txt`, the `security` and `socks` extras, and run
`pytest {posargs:tests}`.

For coverage, use:

```console
make coverage
```

This invokes pytest with `.coveragerc`, verbose output, a terminal report, an
XML report, and coverage of `src/requests`. It is a reporting command rather
than a separate pass/fail threshold in the checked-in Makefile.

Formatting and linting are managed by pre-commit. The checked-in hooks run YAML
validation, debug-statement detection, end-of-file and trailing-whitespace
fixes, isort, Black, pyupgrade with `--py37-plus`, and flake8. The hooks exclude
`docs/` and `ext/`; Black excludes `tests/test_lowlevel.py`. Flake8 ignores
`E203`, `E501`, and `W503`, with narrow per-file ignores recorded in
`setup.cfg`. Run the configured hooks locally with `pre-commit run --all-files`.
The `lint` GitHub workflow runs the same pre-commit configuration on pushes and
pull requests.

The test workflow runs `make` (the default Make target is `init`) and `make ci`
across Ubuntu, macOS, and Windows for CPython 3.9–3.13 plus 3.14-dev and PyPy
3.10/3.11 (with the documented Windows/PyPy exclusion). It also has focused
compatibility jobs that remove both `charset_normalizer` and `chardet`, and that
install `urllib3<2`. These jobs are important when changing dependency or
compatibility behavior: a green default run alone does not cover those
boundaries.

## Documentation workflow

Documentation source lives in `docs/`, is written in reStructuredText, and is
built with Sphinx. The repository-level target is:

```console
make docs
```

It changes into `docs/`, runs `make html`, and produces HTML under
`docs/_build/html`; the generated homepage is
`docs/_build/html/index.html`. The Sphinx configuration uses `docs/index.rst`
as the master document, enables autodoc, intersphinx, todo, and viewcode, and
loads the installed Requests package so the documentation version follows
`requests.__version__`. Documentation contributions should follow the existing
friendly style, keep prose to a soft limit of 79 characters, and use single
quotes in presented Python code.

Read the Docs uses the same `docs/conf.py` but builds with Python 3.12 and the
`dirhtml` builder. Its configuration installs the repository and pinned
`docs/requirements.txt` (currently `Sphinx==7.2.6`), and additionally requests
PDF and EPUB outputs. For lower-level Sphinx checks, `cd docs && make help`
exposes builders such as `linkcheck`, `doctest`, and documentation `coverage`;
they are not part of the root `make docs` target.

## Package metadata and build inputs

`setup.py` is the packaging source of truth. It reads the name, version,
author, license, and other metadata from `src/requests/__version__.py` (the
repository currently declares version `2.32.5`), uses `README.md` as the
long description, and packages the `requests` package from `src/`. Runtime
requirements are `charset_normalizer>=2,<4`, `idna>=2.5,<4`, `urllib3>=1.21.1,<3`,
and `certifi>=2017.4.17`. The supported interpreter floor is Python 3.9.
Optional extras include `socks` (PySocks), `use_chardet_on_py3` (chardet), and
an empty `security` extra.

`MANIFEST.in` includes the README, license, notice, history, and development
requirements, plus Python files and certificates under `tests/`. Thus a source
distribution’s contents are controlled by both the setuptools configuration and
that manifest; changing package metadata or included files should be validated
by building a distribution rather than relying only on an installed checkout.

## Build and publish paths

For a local distribution build and upload, initialize the isolated publishing
environment and use the Makefile target:

```console
make publish
```

The target creates `.publishenv`, installs `twine>=1.5.0` and `build`, runs
`python -m build`, uploads every file in `dist/` with
`python -m twine upload --skip-existing dist/*`, and then removes `build`,
`dist`, and the egg-info directory. This operation requires configured Twine
credentials and is deliberately distinct from ordinary test or documentation
validation. `setup.py publish` is also a legacy shortcut: it runs
`python setup.py sdist bdist_wheel` and then `twine upload dist/*`; prefer the
Makefile or tagged release workflow for repeatable operations.

The checked-in GitHub publish workflow is the repository’s automated tagged
path. A push of a `v*` tag builds distributions with `python -m build` (using
`SOURCE_DATE_EPOCH` from the latest commit), hashes and uploads the artifacts,
generates SLSA provenance, then downloads the artifacts and uses
`pypa/gh-action-pypi-publish` to publish to PyPI. The build job uses the
`publish` environment, and the publish job requires the build and provenance
jobs. No deployment service beyond this GitHub Actions-to-PyPI path is defined
in the repository.

## Versioning, community, and security releases

The release rules distinguish compatibility levels:

* A major release is `vX.0.0` and may contain backwards-incompatible changes;
  it should be infrequent and strongly justified.
* A minor release increments the middle component, remains backwards compatible
  within the major version, and may include miscellaneous bug fixes.
* A hotfix increments the patch component and contains only bugs missed in the
  previous release. Hotfixes do not upgrade vendored dependencies under the
  documented rules.

For a suspected vulnerability, use a draft GitHub Security Advisory rather
than a public issue, and include the shortest reproducible code and its impact.
The security process promises an initial response within two days at the
outside, targets a fix release within two weeks, coordinates a weekday release
and advance notice with named downstream packagers, and publishes the fix,
changelog credit, and relevant commit references on release day. This private
coordination path is separate from ordinary bug reports and feature requests.

## Source references

* [Makefile](../../Makefile), [tox.ini](../../tox.ini), and
  [pyproject.toml](../../pyproject.toml) — commands and test configuration.
* [.pre-commit-config.yaml](../../.pre-commit-config.yaml),
  [setup.cfg](../../setup.cfg), and [requirements-dev.txt](../../requirements-dev.txt)
  — local quality gates and development dependencies.
* [setup.py](../../setup.py), [MANIFEST.in](../../MANIFEST.in), and
  [src/requests/__version__.py](../../src/requests/__version__.py) — package
  metadata and included files.
* [docs/conf.py](../../docs/conf.py), [docs/Makefile](../../docs/Makefile), and
  [.readthedocs.yaml](../../.readthedocs.yaml) — documentation builds.
* [publish workflow](../../.github/workflows/publish.yml),
  [test workflow](../../.github/workflows/run-tests.yml), and
  [lint workflow](../../.github/workflows/lint.yml) — CI and publication paths.
* [release rules](../../docs/community/release-process.rst),
  [contributor guide](../../docs/dev/contributing.rst), and
  [security process](../../.github/SECURITY.md) — community policy.

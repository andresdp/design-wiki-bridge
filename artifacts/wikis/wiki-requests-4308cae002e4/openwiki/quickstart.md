---
type: task-routing guide
title: Repository Wiki Quickstart
description: Start using and changing Requests from installation through its public API, then route runtime, configuration, integration, workflow, testing, and maintenance questions to focused pages. This page keeps the command-level orientation while avoiding subsystem deep dives.
tags: [quickstart, navigation, requests, development]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-3d0184a5939cb5f130012ffc
    resource: repo://docs/dev/contributing.rst
  - id: openwiki-source-c9e1a82cd687899ce2c1ff94
    resource: repo://docs/index.rst
  - id: openwiki-source-64b30f5f2fadfa564d3e2c53
    resource: repo://docs/user/quickstart.rst
  - id: openwiki-source-012f2c78e3b1446dfc35803f
    resource: repo://Makefile
  - id: openwiki-source-9fe3a610596da7b7f2c71115
    resource: repo://setup.py
  - id: openwiki-source-05c295086257edc1b8b34f78
    resource: repo://src/requests/__init__.py
  - id: openwiki-source-2e04105ba5c51dbb7512e6b4
    resource: repo://src/requests/api.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Repository Wiki Quickstart

Requests is a Python HTTP library whose public surface is exposed from the
`requests` package. Use this page to choose the right next stop rather than
reconstructing the implementation from source.

## 1. Install and try the public API

For an application, install the published package:

```console
python -m pip install requests
```

The project supports Python 3.9 and newer. A source checkout can be installed
with `python -m pip install .`; the repository also documents cloning the
GitHub source. See [Installation](../docs/user/install.rst) for the short
installation path and [the README](../README.md) for the supported-feature
summary.

The smallest useful request is:

```python
import requests

response = requests.get("https://api.github.com/events")
response.raise_for_status()
print(response.json())
```

The module-level helpers (`get`, `post`, `put`, `patch`, `delete`, `head`,
`options`, and `request`) return a `Response`. Use `params` for query data,
`data` or `json` for request bodies, `files` for multipart uploads, and
`headers`, `cookies`, `auth`, `timeout`, `proxies`, `verify`, `cert`, and
`stream` for the corresponding request controls. The longer examples in
[User Quickstart](../docs/user/quickstart.rst) cover response content, status,
headers, cookies, redirects, uploads, and streaming.

For persistent cookies, authentication, defaults, or connection reuse, create
an explicit `Session`:

```python
with requests.Session() as session:
    session.headers.update({"User-Agent": "example-client/1.0"})
    response = session.get("https://api.github.com/events", timeout=10)
```

## 2. Choose the system route

A request normally enters through a module-level helper or `Session`, is
prepared into a `PreparedRequest`, receives environment and session settings,
and is sent through a mounted adapter before becoming a `Response`. The
following map points to the page that owns each question:

| If you need to understand or change… | Read next |
| --- | --- |
| How a helper or `Session` turns caller arguments into preparation, sending, hooks, redirects, and a final response | [Request Lifecycle and Control Flow](architecture/request-lifecycle.md) |
| Session defaults, merge precedence, adapters, pools, TLS setup, retries, and cleanup | [Sessions, Adapters, and Connection Transport](architecture/session-transport.md) |
| `Request`, `PreparedRequest`, `Response`, URL/header normalization, bodies, decoding, JSON, and raw streams | [Request, PreparedRequest, and Response Model](concepts/request-response-model.md) |
| Persistent state, cookies, hooks, context-manager cleanup, and prepared-request caveats | [Session State, Settings, Hooks, and Cookies](concepts/session-state-and-cookies.md) |
| urllib3 pools, TLS verification, proxies, client certificates, and environment integration | [urllib3, TLS, Proxy, and Environment Integrations](integrations/urllib3-tls-and-proxies.md) |
| Python/dependency compatibility, CA and `.netrc` behavior, logging, exceptions, warnings, and safe defaults | [Configuration, Compatibility, and Security Operations](operations/configuration-and-security.md) |
| Redirects, authentication challenges, credential stripping, replay, cookies, and history | [Redirect, Authentication, and Credential Safety Workflows](workflows/redirects-and-auth.md) |
| Upload encodings, streaming downloads, decompression, text decoding, and resource release | [Uploads, Downloads, and Content Decoding](workflows/streaming-and-encoding.md) |
| Pytest, doctests, test-server fixtures, mocks, and focused regression coverage | [Behavioral Tests and Local HTTP Harness](testing/behavior-and-test-harness.md) |
| Contributor loop, formatting, documentation, coverage, packaging, and publishing | [Development, Documentation, and Release Workflow](operations/contributing-and-release.md) |

The implementation boundary behind the first two routes is `requests.api` →
`requests.sessions.Session` → `HTTPAdapter`; the detailed pages explain the
control flow and ownership without duplicating it here.

## 3. Repository validation commands

From the repository root, use the Make targets as the stable command-level
interface:

```console
make init          # install development requirements
make test          # run pytest tests
make ci            # run pytest and write report.xml
make coverage      # run tests with coverage for src/requests
make docs          # build Sphinx HTML documentation
make test-readme   # validate README/HISTORY reStructuredText
```

Before submitting code, follow the contributor sequence: establish a passing
baseline, add a regression or feature test, make the change, run the full suite
again, and open a pull request against `main`. Formatting and lint checks are
orchestrated by pre-commit. Route detailed release and documentation work to
[Development, Documentation, and Release Workflow](operations/contributing-and-release.md).

For test behavior, use [Behavioral Tests and Local HTTP Harness](testing/behavior-and-test-harness.md),
not production request code, as the guide to fixtures and protocol boundaries.
For a docs-only change, `make docs` builds the Sphinx site under
`docs/_build/html/`.

## 4. Safe orientation for changes

* Prefer the public helpers and `Session` for callers; use `PreparedRequest`
  and adapters only when the relevant focused page says the lower-level
  boundary is appropriate.
* Keep `verify=True` unless a controlled local test explicitly requires
  otherwise; disabling TLS verification is unsafe for real traffic.
* Use a timeout for network calls and close sessions or use a `with` block when
  their lifetime is explicit.
* Treat redirects, authentication, proxy credentials, and streamed bodies as
  behavior with security or resource implications; start with the workflow
  pages before changing them.
* Keep implementation changes paired with focused tests and then the complete
  `make test` run.

## Source orientation

The public exports and dependency compatibility checks begin in
[`src/requests/__init__.py`](../src/requests/__init__.py). Module-level helper
semantics are in [`src/requests/api.py`](../src/requests/api.py), session
state and dispatch are in [`src/requests/sessions.py`](../src/requests/sessions.py),
and package metadata and dependency constraints are in
[`setup.py`](../setup.py). The command definitions above are maintained in the
repository [`Makefile`](../Makefile).

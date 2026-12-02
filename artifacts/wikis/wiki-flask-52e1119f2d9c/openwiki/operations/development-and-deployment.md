---
type: operational guide
title: Development, Packaging, and Production Operations
description: Supported Python and dependency profiles, local installation, Flask CLI behavior, and repository maintenance checks. Explains the boundary between Flask’s development server and production WSGI or ASGI deployment, including dotenv, debugger, reloader, and proxy-trust cautions.
tags: [development, packaging, deployment, operations, WSGI, ASGI, security]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T13:38:32.140Z
sources:
  - id: openwiki-source-70ab0363e4be6caa7ada8f8a
    resource: repo://.github/workflows/publish.yaml
  - id: openwiki-source-a17e1230d1002cb6cfc9d4c4
    resource: repo://.github/workflows/tests.yaml
  - id: openwiki-source-4d1645cb6317345817452838
    resource: repo://.pre-commit-config.yaml
  - id: openwiki-source-6e09e0d9c31ea84dca1d9414
    resource: repo://.readthedocs.yaml
  - id: openwiki-source-84d685b8577b4a0ab467d682
    resource: repo://docs/cli.rst
  - id: openwiki-source-dc566d6e628f1383e3d81e12
    resource: repo://docs/deploying/asgi.rst
  - id: openwiki-source-a97b05f4664f5893b0680355
    resource: repo://docs/deploying/index.rst
  - id: openwiki-source-2ce35bf11585e50531bfcdf3
    resource: repo://docs/deploying/proxy_fix.rst
  - id: openwiki-source-397fd1245feb8832e126be87
    resource: repo://docs/installation.rst
  - id: openwiki-source-9d22c70180ae5bc1788bddfe
    resource: repo://docs/server.rst
  - id: openwiki-source-05ccef8d4cf1698187f20464
    resource: repo://pyproject.toml
  - id: openwiki-source-ae1a4321fad29b260ac46a97
    resource: repo://src/flask/app.py
  - id: openwiki-source-2f182557d2fa5b4413c75378
    resource: repo://src/flask/cli.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---

# Development, Packaging, and Production Operations

Flask is a WSGI application, not a complete production HTTP stack. The repository therefore has two distinct operational concerns:

- **Application development:** create an isolated environment, install Flask, discover an app with `flask`, and use the development server for local feedback.
- **Project maintenance and release:** run the locked test, typing, style, and documentation checks, then build the distribution artifacts.
- **Deployment:** place the application behind a dedicated WSGI server or a hosting platform. If an ASGI server is required, explicitly adapt the WSGI application with middleware.

The development server, interactive debugger, and code reloader are convenience tools. They are not production infrastructure, even when the application is private or reachable by only one user.

## Supported installation profiles

The package requires Python **3.9 or newer**. A normal install brings the core runtime dependencies:

- Werkzeug, the WSGI and server foundation.
- Jinja, with MarkupSafe for safe template rendering.
- ItsDangerous, used for signing session-cookie data.
- Click, which supplies the `flask` command and command extension mechanism.
- Blinker, which supports signals.

The optional profiles are deliberately separate:

- `async` installs `asgiref`; it is useful when adapting Flask to ASGI.
- `dotenv` installs `python-dotenv`; it enables automatic dotenv loading for `flask` commands and `Flask.run`.
- The `tests`, `typing`, `docs`, `docs-auto`, `pre-commit`, and `dev` dependency groups in `pyproject.toml` are repository-maintenance profiles, not requirements for running an installed Flask application.

Use a virtual environment for both development and production so that one project’s Python and dependency versions do not affect another project or the operating system. A minimal local setup is:

```text
$ python3 -m venv .venv
$ . .venv/bin/activate
$ pip install Flask
```

On Windows, create the environment with `py -3 -m venv .venv`, activate `.venv\\Scripts\\activate`, and install with `pip install Flask`.

## Local application discovery and `flask run`

The installed `flask` script is a Click command, not an application-specific script. It needs an import target. `--app` accepts a file path or dotted import path and an optional `:name`; the name can identify an app instance or a factory with literal arguments, for example:

```text
$ flask --app hello run
$ flask --app 'hello:create_app("dev")' run
```

Without `--app`, Flask searches for `wsgi.py` or `app.py` and detects common instance or factory names. Application discovery happens before the command uses the application context, so a failed import or factory initialization is an application-startup failure rather than a server response.

`flask run` starts the local development server, normally at `http://127.0.0.1:5000/`. Change the port with `flask run --port 5001`. In debug mode, `--debug` enables the interactive debugger and reloader; `--extra-files` adds files to watch and `--exclude-patterns` ignores matching files. The CLI is preferred over calling `app.run()` for reloading.

```mermaid
flowchart TD
    command["flask --app target run"] --> dotenv["Load dotenv defaults when enabled"]
    dotenv --> discover["Import app or call factory"]
    discover --> debug["Apply FLASK_DEBUG or --debug"]
    debug --> devserver["Start Werkzeug development server"]
    devserver --> reload["Debug reloader watches source"]
    production["Production entrypoint"] --> wsgi["Dedicated WSGI server"]
    wsgi --> application["Flask WSGI application"]
    asgi["ASGI deployment"] --> adapter["asgiref WsgiToAsgi"]
    adapter --> asgis["ASGI server"]
    asgis --> application
```

*The development path and the explicit WSGI or ASGI production boundaries.*

`Flask.run()` is also available from Python, but put it under an `if __name__ == "__main__":` guard so importing the module for a production server does not start a second server. When invoked by the CLI, Flask ignores a blocking `app.run()` call and tells the developer to use that guard. The method is still a development server and must not be used for production.

## Dotenv, debug, and reloader safety

When `python-dotenv` is installed, the CLI searches upward from the invocation directory for `.env` and `.flaskenv`; `--env-file` can supply another file. Precedence is direct environment variables, then `.env`, then `.flaskenv`. The repository guidance is to keep public settings such as `FLASK_APP` in `.flaskenv` and keep private values in an uncommitted `.env`. Set `FLASK_SKIP_DOTENV=1` when a project runner or deployment system loads environment variables itself. The variables must be present before the application is imported if they affect application configuration.

`Flask.run()` also loads the nearest dotenv files by default when support is installed. This can change the working directory to the directory containing the first file found. Disable it with `load_dotenv=False` when that implicit behavior is inappropriate. Production servers do not automatically reproduce the CLI’s dotenv workflow; use the deployment platform’s secret/configuration mechanism, or call `flask.cli.load_dotenv` deliberately when that is truly required.

Debug mode is for diagnosis, not protection. It exposes an interactive debugger and enables automatic reloading; the debugger can execute code unless its evaluation feature is disabled. The CLI may keep running after a reload introduces a syntax or initialization error and show the interactive debugger on the next request, which is useful locally but an unsafe failure mode for an exposed service. Never expose the debugger or reloader as a production recovery strategy.

## Production deployment boundary

A production deployment should run the Flask WSGI application with a dedicated WSGI server or a managed hosting platform. The WSGI server translates HTTP requests into the WSGI environment and translates Flask’s WSGI responses back to HTTP. A separate HTTP server can sit in front as a reverse proxy for capabilities such as TLS termination, routing, and connection handling.

The repository documents several server and platform choices, but does not mandate one: evaluate worker model, concurrency, timeouts, resource limits, observability, and operational support for the application. “Production” means any non-development deployment, including a private or local service. The built-in server is explicitly not designed to be sufficiently secure, stable, or efficient.

For an ASGI platform, Flask remains a WSGI application. Wrap it with `asgiref.wsgi.WsgiToAsgi`, expose the resulting `asgi_app`, and serve that object with an ASGI server such as Hypercorn:

```python
from asgiref.wsgi import WsgiToAsgi
from flask import Flask

app = Flask(__name__)

...

asgi_app = WsgiToAsgi(app)
```

```text
$ hypercorn module:asgi_app
```

This adapter is the repository’s recommended bridge because it integrates with the event loop used for Flask’s async support. It does not turn Flask into a native ASGI application; the adapter remains an explicit deployment boundary.

### Reverse proxies and forwarded headers

A proxy changes what the application sees: Flask receives the proxy’s local connection rather than the original external connection. If the proxy sets `X-Forwarded-*` headers, apply Werkzeug’s `ProxyFix` only when the application is actually behind that proxy, and configure the number of trusted proxies separately for each header:

```python
from werkzeug.middleware.proxy_fix import ProxyFix

app.wsgi_app = ProxyFix(
    app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1
)
```

Forwarded headers are client-controlled unless a trusted proxy overwrites them. Trusting the wrong number of proxies can let an attacker forge the client address, scheme, host, or prefix, so incorrect `ProxyFix` configuration is a security issue.

## Repository maintenance and release checks

These checks validate the Flask repository itself; they are separate from choosing and operating an application server:

- `tox` runs pytest across Python 3.9–3.13 and PyPy, plus `tests-min` for minimum dependency versions and `tests-dev` for dependency development branches. The base test environment builds and tests a wheel with the locked test dependencies.
- `tox -e typing` runs strict mypy and basic-mode pyright against `src` and `tests/type_check`.
- `tox -e style` runs all pre-commit hooks. The pinned hooks include Ruff linting and formatting, `uv-lock`, merge-conflict and debug-statement checks, byte-order-marker and whitespace cleanup, and end-of-file normalization.
- `tox -e docs` runs `sphinx-build -E -W -b dirhtml docs docs/_build/dirhtml`; warnings are errors. `tox -e docs-auto` uses `sphinx-autobuild` for local rebuilding while watching `src` and `docs`.
- The Read the Docs configuration uses Python 3.13 and runs the equivalent warning-as-error Sphinx build with `uv`.
- `uv build` creates the wheel and source distribution. Tagged GitHub releases build once, upload the `dist/` artifacts, create a draft release, and publish to PyPI through trusted publishing.

The practical pre-release sequence is therefore: run the locked tests and typing checks, run pre-commit, build the documentation with warnings treated as errors, and run `uv build`. None of these repository checks makes the development server suitable for production; deployment still requires an appropriate WSGI or ASGI boundary.

## Related guidance

- [Application discovery and the CLI](../workflows/cli-application-discovery.md)
- [Extensions and middleware](../integrations/extensions-and-middleware.md)
- [Testing strategy](../testing/test-strategy.md)
- [Architecture overview](../architecture/overview.md)

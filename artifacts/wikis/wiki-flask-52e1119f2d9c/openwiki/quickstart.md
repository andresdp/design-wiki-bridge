---
type: concept
title: Repository Wiki Quickstart
description: A task-oriented map of Flask's architecture, request and CLI workflows, configuration, integrations, testing, and operations. Use it to choose the smallest domain page to read before changing code.
tags: [quickstart, architecture, workflows, testing, operations]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T13:38:32.140Z
sources:
  - id: openwiki-source-05ccef8d4cf1698187f20464
    resource: repo://pyproject.toml
  - id: openwiki-source-b6121cb15022376f47512fa4
    resource: repo://src/flask/__init__.py
  - id: openwiki-source-ae1a4321fad29b260ac46a97
    resource: repo://src/flask/app.py
  - id: openwiki-source-2f182557d2fa5b4413c75378
    resource: repo://src/flask/cli.py
  - id: openwiki-source-0f9964e87a4ec754e00c034b
    resource: repo://src/flask/config.py
  - id: openwiki-source-f0a6e7dc03522b2682f88655
    resource: repo://tests/conftest.py
  - id: openwiki-source-c269ea70514c11cd02f276d3
    resource: repo://tests/test_appctx.py
  - id: openwiki-source-5cc33260d07eae4db0d7e2bb
    resource: repo://tests/test_blueprints.py
  - id: openwiki-source-9ec6473d05fcc2cd40915af2
    resource: repo://tests/test_cli.py
  - id: openwiki-source-e735944b37f08440ceccaeb0
    resource: repo://tests/test_reqctx.py
  - id: openwiki-source-f8fbdb5e169c24c269697624
    resource: repo://tests/test_user_error_handler.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---

# Repository Wiki Quickstart

Flask is a lightweight WSGI framework: the public `Flask` object combines routing, request dispatch, configuration, templates, static resources, CLI commands, and extension hooks, while Werkzeug, Jinja, Click, and itsdangerous provide important underlying boundaries. The package deliberately offers conventions rather than enforcing an application layout, so the right change usually starts with the ownership page below rather than with a broad source search.

## Find the right page for the change

| If you are changing… | Start here | Then inspect |
| --- | --- | --- |
| Application construction, routes, endpoints, blueprints, static files, templates, or instance resources | [Application, Routing, Blueprints, and Resource Model](architecture/application-model.md) | [Flask Architecture and Ownership Boundaries](architecture/overview.md) |
| `current_app`, `request`, `session`, `g`, context lifetime, or context-local behavior | [Application and Request Context Semantics](concepts/contexts-and-proxies.md) | [WSGI Runtime, Contexts, and Dispatch Engine](architecture/request-runtime.md) |
| WSGI entry, routing/dispatch order, response finalization, teardown, exceptions, signals, or async views | [End-to-End Request and Response Workflow](workflows/request-lifecycle.md) | [WSGI Runtime, Contexts, and Dispatch Engine](architecture/request-runtime.md) and [Error Handling, Logging, and Teardown Workflow](workflows/error-and-teardown.md) |
| Defaults, environment/config files, sessions, Jinja loading, JSON, or application-owned state | [Configuration, Resources, Sessions, Templates, and JSON](architecture/configuration-and-state.md) | [Extension, Middleware, and Server Integration Contracts](integrations/extensions-and-middleware.md) |
| An extension, middleware wrapper, custom request/response class, session or JSON backend, signal handler, or blueprint integration | [Extension, Middleware, and Server Integration Contracts](integrations/extensions-and-middleware.md) | [Application, Routing, Blueprints, and Resource Model](architecture/application-model.md) |
| `flask` command discovery, factories, dotenv, app context in commands, or the development server | [CLI Application Discovery and Command Workflow](workflows/cli-application-discovery.md) | [Development, Packaging, and Production Operations](operations/development-and-deployment.md) |
| Error handlers, propagation, logging, or guaranteed cleanup | [Error Handling, Logging, and Teardown Workflow](workflows/error-and-teardown.md) | [End-to-End Request and Response Workflow](workflows/request-lifecycle.md) |
| A test fixture, focused contract, or regression | [Tests, Fixtures, and Validation Matrix](testing/test-strategy.md) | The corresponding domain page and its focused `tests/test_*.py` module |
| Python/dependency support, installation, debug/reloader safety, WSGI deployment, docs, or packaging | [Development, Packaging, and Production Operations](operations/development-and-deployment.md) | [Extension, Middleware, and Server Integration Contracts](integrations/extensions-and-middleware.md) |

The architecture pages explain ownership and state; workflow pages explain ordering and failure paths; integration pages explain supported seams; testing and operations pages explain how to validate and run the result. For cross-cutting changes, read the first page in the table and follow its “then inspect” link before editing a shared hook.

## The smallest useful mental model

At the package boundary, `flask.__init__` re-exports the normal application-facing surface: `Flask`, `Blueprint`, `Config`, `Request`, `Response`, context proxies, helpers, JSON functions, templates, and signals. The concrete `Flask` class is the WSGI callable and owns runtime orchestration; sans-I/O application and blueprint primitives describe setup and registration; Werkzeug supplies WSGI/request/routing machinery; Jinja renders templates; Click powers the `flask` CLI. Configuration and extension contracts sit between these layers rather than requiring an extension to own an app instance.

A normal request follows this shape:

```mermaid
sequenceDiagram
    participant Server as WSGI server
    participant App as Flask app
    participant Ctx as Request and app contexts
    participant Dispatch as Dispatch engine
    participant View as View or error handler
    participant Client as Client
    Server->>App: call environ and start_response
    App->>Ctx: create and push request context
    App->>Dispatch: preprocess and dispatch
    Dispatch->>View: invoke matched handler
    View-->>Dispatch: return view result
    Dispatch->>App: make response and postprocess
    App-->>Server: response iterable
    App->>Ctx: pop contexts and run teardown
    Server-->>Client: status, headers, body
```

This is a navigation diagram, not a substitute for the detailed ordering rules: session opening, URL matching, signals, error conversion, response callbacks, and teardown are documented in [End-to-End Request and Response Workflow](workflows/request-lifecycle.md). The concrete WSGI boundary is `Flask.wsgi_app`; middleware can wrap `app.wsgi_app` while retaining the original application object.

## Common change recipes

### Add or change an endpoint

Use `@app.route` or `add_url_rule` for application-owned routes; use a `Blueprint` when the feature is a reusable or separately registered unit. Check endpoint naming, methods, URL converters, registration order, and whether a static or template resource belongs to the application or blueprint. Read [Application, Routing, Blueprints, and Resource Model](architecture/application-model.md), then verify behavior in routing and blueprint tests through [Tests, Fixtures, and Validation Matrix](testing/test-strategy.md).

### Change request behavior safely

Start at [End-to-End Request and Response Workflow](workflows/request-lifecycle.md). Preserve the ordering around context push, session opening, URL matching, `before_request`, dispatch, response conversion, `after_request`, session saving, signals, and teardown. If the change affects exception or cleanup behavior, also read [Error Handling, Logging, and Teardown Workflow](workflows/error-and-teardown.md); teardown is an invariant even when an unhandled error interrupts dispatch.

### Add configuration or replace a backend

Use [Configuration, Resources, Sessions, Templates, and JSON](architecture/configuration-and-state.md) to identify the owner and lifecycle of the state. Flask configuration is dict-like and supports loading from Python objects/files and environment-selected files; settings that alter sessions, templates, JSON, or resource paths must be checked against their integration contract. For a pluggable implementation, read [Extension, Middleware, and Server Integration Contracts](integrations/extensions-and-middleware.md) before changing a public hook.

### Add a CLI command or change discovery

The installed `flask` entry point is `flask.cli:main`. Start with [CLI Application Discovery and Command Workflow](workflows/cli-application-discovery.md): it covers `--app`/`FLASK_APP`, `app.py` and `wsgi.py` conventions, application factories, dotenv precedence, app-context commands, blueprint command groups, and `flask run`. Test discovery and command behavior in `tests/test_cli.py` and keep production serving concerns in [Development, Packaging, and Production Operations](operations/development-and-deployment.md).

### Change tests or validate a regression

The repository uses pytest with `tests` as its configured test path, warnings treated as errors, and reusable fixtures for an app, app context, request context, test client, temporary import paths, and context-leak detection. Begin with [Tests, Fixtures, and Validation Matrix](testing/test-strategy.md); choose the narrowest focused module (`test_basic.py`, `test_reqctx.py`, `test_cli.py`, `test_config.py`, `test_sessions`-related tests, and so on), then run the broader matrix when changing shared runtime code.

## Source and project orientation

- `src/flask/__init__.py` is the public import map; avoid treating every re-export as an independent subsystem.
- `src/flask/app.py` contains concrete WSGI/runtime orchestration, dispatch, response finalization, contexts, and application-level hooks.
- `src/flask/ctx.py` owns context objects and context-local behavior; `src/flask/globals.py` exposes the proxies.
- `src/flask/cli.py` owns application discovery, dotenv loading, Click integration, and the development-server command.
- `src/flask/config.py`, `sessions.py`, `templating.py`, `json/`, `testing.py`, and `signals.py` own the corresponding state or boundary contracts.
- `tests/conftest.py` establishes the shared test environment and actively detects leaked request contexts; focused modules under `tests/` are the executable contract map.
- `pyproject.toml` declares Python `>=3.9`, runtime dependencies, optional `async` and `dotenv` extras, the `flask` console script, pytest configuration, and tox environments.

For first orientation, read this page, then the one domain page matching your task. Only move to the broader architecture and runtime pages when the change crosses ownership boundaries or changes lifecycle ordering.

---
type: concept
title: Flask Architecture and Ownership Boundaries
description: Flask exposes a small public package surface around an explicit application object, while separating sans-I/O registration and routing policy from the concrete WSGI runtime. This page explains where blueprints, Werkzeug, wrappers, and extension hooks belong, and which layer owns each responsibility.
tags: [Flask, architecture, WSGI, blueprints, extensions]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T13:38:32.140Z
sources:
  - id: openwiki-source-00f2abcd9284b53c93fb87e6
    resource: repo://docs/design.rst
  - id: openwiki-source-b6121cb15022376f47512fa4
    resource: repo://src/flask/__init__.py
  - id: openwiki-source-ae1a4321fad29b260ac46a97
    resource: repo://src/flask/app.py
  - id: openwiki-source-647a6682b3a1b0a0b6b64b13
    resource: repo://src/flask/sansio/app.py
  - id: openwiki-source-6416716285e72270b74f5b26
    resource: repo://src/flask/sansio/blueprints.py
  - id: openwiki-source-0ea3071c8a8d9e425b7d1ba3
    resource: repo://src/flask/sansio/scaffold.py
  - id: openwiki-source-3252571cde0e982822f0f40b
    resource: repo://src/flask/typing.py
  - id: openwiki-source-6d96333596e749d2dff8411c
    resource: repo://src/flask/wrappers.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---

# Flask Architecture and Ownership Boundaries

Flask is an explicit application-object framework. `Flask(__name__)` is both the application registry and the WSGI callable: it owns configuration, routes, views, templates, error handlers, request processing, and the application’s resource roots. The import name is architectural state, not just a label: it is used to discover package resources and can provide useful context to extensions ([design rationale](../../docs/design.rst) and [`Flask`][flask-app]).

The public package surface in [`flask/__init__.py`][flask-init] intentionally gathers the objects most application code uses: `Flask`, `Blueprint`, `Request`, `Response`, context proxies such as `current_app`, `request`, `session`, and `g`, routing and response helpers, template helpers, JSON helpers, and lifecycle signals. The package is therefore a façade over several ownership layers rather than the owner of all behavior itself.

## The boundary in one view

```mermaid
flowchart TD
    Public["flask public package"] --> App["Flask concrete runtime"]
    Public --> Blueprint["Blueprint concrete integration"]
    App --> SansApp["sans-I/O App"]
    Blueprint --> SansBlueprint["sans-I/O Blueprint"]
    SansApp --> Scaffold["Scaffold registration primitives"]
    SansBlueprint --> Scaffold
    App --> Werkzeug["Werkzeug WSGI and routing"]
    App --> Context["request and app contexts"]
    App --> Wrappers["Flask Request and Response wrappers"]
    Extensions["extensions and application code"] --> Public
    Extensions --> Hooks["decorators, signals, class attributes"]
    Hooks --> SansApp
    Hooks --> SansBlueprint
```

*The diagram shows policy and registration in the sans-I/O layer, with WSGI execution and Flask-specific integration owned by the concrete layer.*

### Sans-I/O owns declarations and registration policy

`flask.sansio.scaffold.Scaffold` is the shared base for `App` and `Blueprint`. It owns the registration-shaped state: view functions, scoped error handlers, before/after/teardown callbacks, template context processors, URL preprocessors, and URL-default functions. Its decorators are setup operations guarded by `setupmethod`; the common `route` decorator ultimately delegates to `add_url_rule` ([`Scaffold`][scaffold]). The base deliberately defines the interface and shared state, while concrete URL-rule registration is implemented by `App` or by a blueprint setup state.

`flask.sansio.app.App` is the application policy and configuration layer. It owns the URL map class and rule class, configuration-backed attributes, JSON provider selection, Jinja environment selection, aborter selection, and extension-relevant class attributes such as `app_ctx_globals_class`, `config_class`, `url_map_class`, `url_rule_class`, and `json_provider_class` ([`App`][sansio-app]). It does not itself accept a WSGI environment; that boundary belongs to `Flask`.

`flask.sansio.blueprints.Blueprint` is a deferred registration container. Blueprint decorators record callbacks rather than requiring an application immediately. Registration creates a `BlueprintSetupState`, applies the registration options, prefixes routes and endpoint names, merges scoped hooks and handlers into the application, then runs deferred callbacks. Registration can be repeated with different names and URL prefixes, but setup methods reject changes after the blueprint has been registered because later mutations could not be applied consistently ([`Blueprint`][sansio-blueprints]). Nested blueprints compose URL prefixes, subdomains, and dotted names during registration.

This separation is the key safe-change rule: code that only declares routes, handlers, template hooks, or blueprint composition should depend on sans-I/O contracts; code that changes environment handling, contexts, response conversion, or WSGI behavior belongs in the concrete runtime.

## Concrete Flask owns execution

`flask.app.Flask` subclasses `sansio.App` and adds the WSGI-facing runtime. Its constructor creates the CLI group and installs the application’s static route while retaining the application’s resource and configuration identity ([`Flask`][flask-app]). `Flask.wsgi_app` creates and pushes a request context, invokes `full_dispatch_request`, converts the response through the WSGI callable, and pops the context in `finally`, including teardown/error handling. `__call__` delegates to `wsgi_app`, so the object remains the application callable while the execution layer remains replaceable ([`wsgi_app`][wsgi]).

The dispatch path has a clear ownership sequence:

1. The WSGI server calls `Flask.__call__`, which enters `wsgi_app`.
2. The request context binds Flask’s request object and Werkzeug’s environment to the active context.
3. `full_dispatch_request` runs request-start signaling and preprocessing, dispatches the matched endpoint, catches user exceptions, and finalizes the return value.
4. `dispatch_request` relies on the Werkzeug-bound rule and Flask’s `view_functions` mapping; automatic `OPTIONS` handling is produced here when configured.
5. `finalize_request` converts accepted return values to the configured response class, runs postprocessing, and emits the finished signal.
6. Context teardown runs even when dispatch fails.

```mermaid
sequenceDiagram
    participant Server as WSGI server
    participant Runtime as Flask runtime
    participant Context as request context
    participant Router as Werkzeug router
    participant View as view function
    Server->>Runtime: call environ and start_response
    Runtime->>Context: create and push
    Runtime->>Router: bind and match request
    Runtime->>View: dispatch matched endpoint
    View-->>Runtime: response return value
    Runtime->>Runtime: make response and process hooks
    Runtime-->>Server: WSGI response iterable
    Runtime->>Context: pop and run teardown
```

*The sequence shows the concrete runtime boundary around Werkzeug matching, view dispatch, response finalization, and context teardown.*

## Werkzeug integration is a boundary, not an implementation detail

Flask delegates protocol and routing mechanics to Werkzeug: `Flask.add_url_rule` creates the configured `url_rule_class`, adds it to the configured `url_map`, and maps the endpoint to the view while preventing accidental endpoint replacement ([`add_url_rule`][add-rule]). The Flask request and response classes subclass Werkzeug’s wrappers. Flask’s `Request` adds matched endpoint, view arguments, routing exception, blueprint identity, and Flask configuration limits; `Response` supplies Flask defaults and app-aware cookie/JSON behavior ([`wrappers.py`][wrappers]). This lets extensions use Flask’s richer objects while retaining Werkzeug’s WSGI and HTTP foundations.

The integration is also deliberately replaceable. Set `Flask.request_class` or `Flask.response_class` to subclasses when an application needs custom request or response behavior. Override `url_map_class`, `url_rule_class`, `json_provider_class`, `aborter_class`, or `jinja_environment` when the policy boundary is the relevant one. For middleware, wrap `app.wsgi_app`, not the application object itself; this preserves the original `Flask` registry and methods while inserting WSGI behavior ([`wsgi_app`][wsgi]).

## Extension-facing hooks and invariants

Flask’s extension model is a set of narrow hooks rather than a large plugin superclass:

- **Registration hooks:** `route`, `add_url_rule`, blueprint `record`/`record_once`, `register_blueprint`, and scoped request/template/error decorators. Blueprint setup callbacks receive `BlueprintSetupState`, which exposes the target app and effective registration options.
- **Runtime hooks:** before-request, after-request, teardown, error-handler, URL preprocessing, template-context, and shell-context callbacks. Their scope is tracked as application-wide or by registered blueprint name; endpoint names and request blueprint names reflect nesting and registration aliases.
- **Replaceable classes and providers:** request/response classes, config and app-context globals classes, URL map/rule classes, Jinja environment, aborter, session interface, and JSON provider. The typing contracts document that route, preprocessing, error, teardown, and template hooks may be synchronous or awaitable ([`typing.py`][typing]).
- **Observability and context:** lifecycle signals, `current_app`, `request`, `session`, and `g` are public integration surfaces. They require an active context; context ownership remains in the concrete runtime.

Two invariants matter when extending or changing the architecture. First, setup must happen before the first request and before a blueprint is registered: `setupmethod` prevents inconsistent late mutations. Second, endpoint names are registry keys. Blueprint registration prefixes them and rejects collisions, so changing names, nesting, or registration order can change routing and URL-building behavior. These invariants are exercised by the blueprint and basic application tests, including repeated blueprint registration and WSGI middleware wrapping ([`test_blueprints.py`][bp-tests], [`test_basic.py`][basic-tests]).

## What does not belong in Flask’s core

Flask is intentionally a glue layer around Werkzeug and Jinja. It does not own a database abstraction, form system, or authentication policy; those are extension concerns. An extension should register behavior against an application or blueprint, use the documented context and callback surfaces, and avoid mutating internal registries directly. Applications remain free to create multiple explicit `Flask` instances, subclass the runtime, or use an application factory, which is why implicit global application state is not the architectural center ([`docs/design.rst`][design]).

[flask-init]: ../../src/flask/__init__.py
[flask-app]: ../../src/flask/app.py
[sansio-app]: ../../src/flask/sansio/app.py
[sansio-blueprints]: ../../src/flask/sansio/blueprints.py
[scaffold]: ../../src/flask/sansio/scaffold.py
[add-rule]: ../../src/flask/sansio/app.py
[wsgi]: ../../src/flask/app.py
[wrappers]: ../../src/flask/wrappers.py
[typing]: ../../src/flask/typing.py
[bp-tests]: ../../tests/test_blueprints.py
[basic-tests]: ../../tests/test_basic.py
[design]: ../../docs/design.rst

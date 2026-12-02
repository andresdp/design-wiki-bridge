---
type: integration contract
title: Extension, Middleware, and Server Integration Contracts
description: Safe boundaries for extending Flask applications without coupling an extension to one app instance. Covers factory-friendly initialization, request and teardown hooks, custom request/response and JSON/session backends, signals, blueprints, WSGI middleware, and async adaptation.
tags: [extensions, middleware, WSGI, async, blueprints, sessions]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T13:38:32.140Z
sources:
  - id: openwiki-source-dc566d6e628f1383e3d81e12
    resource: repo://docs/deploying/asgi.rst
  - id: openwiki-source-2ce35bf11585e50531bfcdf3
    resource: repo://docs/deploying/proxy_fix.rst
  - id: openwiki-source-00f2abcd9284b53c93fb87e6
    resource: repo://docs/design.rst
  - id: openwiki-source-720c04387e6f3d2fc37ab0e2
    resource: repo://docs/extensiondev.rst
  - id: openwiki-source-ae1a4321fad29b260ac46a97
    resource: repo://src/flask/app.py
  - id: openwiki-source-4156e74a01a89a62b8027d95
    resource: repo://src/flask/ctx.py
  - id: openwiki-source-671fb4986dd24781d58fa83d
    resource: repo://src/flask/json/provider.py
  - id: openwiki-source-647a6682b3a1b0a0b6b64b13
    resource: repo://src/flask/sansio/app.py
  - id: openwiki-source-6416716285e72270b74f5b26
    resource: repo://src/flask/sansio/blueprints.py
  - id: openwiki-source-0ea3071c8a8d9e425b7d1ba3
    resource: repo://src/flask/sansio/scaffold.py
  - id: openwiki-source-6623def2bb58fc66c12d3d25
    resource: repo://src/flask/sessions.py
  - id: openwiki-source-19061ad4184e1ec6e2a8a461
    resource: repo://src/flask/signals.py
  - id: openwiki-source-348912dd3d0e7f05ba63cd33
    resource: repo://tests/test_signals.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---

# Extension, Middleware, and Server Integration Contracts

Flask's integration model is deliberately explicit: the application object owns configuration and runtime state, while extensions attach behavior during setup and resolve the active application at request time. This supports application factories, multiple applications in one process, subclassing, and ordinary WSGI composition without making an extension choose a global app.

## The extension lifecycle: configure once, resolve per request

The normal extension shape is an application-independent object with an optional convenience constructor and an `init_app(app)` method:

```python
class HelloExtension:
    def __init__(self, app=None):
        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        app.before_request(...)
```

`init_app` is the setup-time boundary. It can read application configuration, register hooks, register a blueprint, and put application-specific state in `app.extensions` under a unique key. It must not retain `self.app`: the same extension instance may initialize multiple applications, and factory-created applications may not exist when the extension module is imported. At request time, use `current_app` and context-local objects such as `g`, or retrieve the per-application extension state from `current_app.extensions`.

```mermaid
sequenceDiagram
    participant Factory as Application Factory
    participant Ext as Extension Instance
    participant App as Flask Application
    participant Req as Request Context
    participant Hook as Extension Hook

    Factory->>App: create Flask instance
    Factory->>Ext: init_app(App)
    Ext->>App: read config and register hooks
    Ext->>App: store per-app state in extensions
    Req->>App: dispatch request
    App->>Hook: invoke before or after request hook
    Hook->>App: resolve current_app state
```

*This sequence shows setup-time registration followed by request-time lookup; the extension instance is not the owner of an application reference.*

Do not change configuration after setup is complete and workers begin serving requests. Configuration is shared application state, and late changes are not guaranteed to be visible consistently to other workers. Use namespaced configuration keys (for example, `EXTENSION_TIMEOUT`) to avoid collisions.

For request-scoped resources, a common contract is `before_request` to initialize or lazily acquire data, `g` to hold it for the active application context, and `teardown_request` or `teardown_appcontext` to release it. `g` lasts for an application context, which also exists for CLI commands; use request teardown for data valid only during a request and app-context teardown for resources that must close when the application context ends. Teardown callbacks receive an exception when appropriate, their return values are ignored, and cleanup code should not allow a new exception to escape. An extension that can defer work may instead expose a `get_db`-style accessor that initializes and caches a connection only when a view needs it.

## Hooks, ordering, and failure behavior

Setup decorators such as `before_request`, `after_request`, and `teardown_request` are registration APIs, not request-time mutation APIs. App hooks apply globally; blueprint hooks apply only to requests handled by that blueprint, while `before_app_request` and its counterparts let a blueprint contribute application-wide hooks.

The request path is broadly:

```mermaid
flowchart TD
    A["WSGI server calls app"] --> B["Push request and app contexts"]
    B --> C["Open session"]
    C --> D["Match URL"]
    D --> E["URL preprocessors"]
    E --> F["before_request hooks"]
    F --> G{"Hook returned response?"}
    G -->|yes| H["Finalize response"]
    G -->|no| I["Dispatch view"]
    I --> H
    H --> J["after_request hooks and save session"]
    J --> K["Send response"]
    K --> L["teardown request"]
    L --> M["teardown app context"]
```

*This flow highlights the session boundary, short-circuiting before hooks, response processing, and cleanup boundaries.*

A non-`None` result from a `before_request` function is treated as the view result and stops further request handling. `after_request` functions receive and must return a response; they run in reverse registration order, and an exception can prevent remaining after hooks from running. Do not put must-run cleanup there. Teardown functions run when the context is popped, including manually pushed test contexts, and are the reliable cleanup boundary even when dispatch fails. Flask also emits signals around these boundaries; signal receivers are observers, not substitutes for teardown guarantees.

## Signals: observation without app coupling

Flask's built-in Blinker signals include `request_started`, `request_finished`, `request_tearing_down`, `got_request_exception`, `appcontext_pushed`, `appcontext_popped`, `appcontext_tearing_down`, `template_rendered`, `before_render_template`, and `message_flashed`. Receivers receive the sending application as `sender`; connect with the app as sender when an integration should observe only one application, and disconnect when the observer's lifetime ends. Request signals are sent with Flask's async wrapper, so async receivers can participate where supported.

Signals are useful for instrumentation, auditing, and test observation. They do not replace `teardown_request` or `teardown_appcontext`: teardown is part of context popping, while other request events can be skipped when an error happens early. Tests demonstrate app-scoped connections, request event ordering, exception notification, context push/pop, and template context mutation in `tests/test_signals.py`.

## Middleware and the preserved application object

`Flask.__call__` delegates to `wsgi_app`, the actual WSGI application. Wrap `app.wsgi_app`, not the `app` variable itself:

```python
from werkzeug.middleware.proxy_fix import ProxyFix

app.wsgi_app = ProxyFix(
    app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1
)
```

This preserves the Flask object for configuration, `test_client`, route registration, and extension access while inserting middleware around the WSGI boundary. Middleware receives the WSGI environment before Flask creates contexts and returns an iterable after Flask produces the response. Multiple wrappers form an outer-to-inner chain, so ordering matters.

`ProxyFix` is safe only when the deployment is actually behind a proxy and each `x_*` count matches the number of trusted proxies setting that header. Forwarded headers can be forged by clients; trusting too many hops is a security problem. An ASGI server cannot call Flask directly as an ASGI application. Wrap the Flask WSGI callable with `asgiref.wsgi.WsgiToAsgi`, then serve the resulting `asgi_app` with an ASGI server such as Hypercorn.

```mermaid
flowchart LR
    Client["Client"] --> Proxy["Reverse proxy"]
    Proxy --> Outer["Outer WSGI middleware"]
    Outer --> Fix["Optional ProxyFix"]
    Fix --> FlaskWSGI["app.wsgi_app"]
    FlaskWSGI --> Contexts["Flask contexts and dispatch"]
    Contexts --> Response["WSGI response"]
```

*This diagram shows middleware wrapping the WSGI entrypoint while Flask remains the application object.*

## Custom request, response, and JSON contracts

Subclassing `Flask` is an intentional integration point. The application class exposes class attributes for the request and response types, and request-context construction instantiates `app.request_class(environ)` and assigns `request.json_module = app.json`. A custom request class can therefore add parsing or request-specific behavior while remaining the object used by the context. A custom response class must preserve the response behavior expected by `make_response` and `process_response`; response hooks must return an instance compatible with `app.response_class`. `tests/test_subclassing.py` demonstrates overriding a Flask method (`log_exception`) through a subclass.

JSON is a provider contract rather than a collection of fixed global functions. `json_provider_class` is instantiated during app construction as `app.json`; a provider should implement at least `dumps` and `loads`, while inherited methods provide file operations and JSON response construction. You may set `json_provider_class` on a Flask subclass or replace `app.json` with a provider instance. The provider keeps a weak reference to its app and constructs responses with the app's `response_class`. Flask's `make_response` converts dict and list view results through `self.json.response`, so a custom provider affects both explicit JSON operations and these automatic conversions.

## Session backends and concurrency

A custom session backend implements `SessionInterface.open_session(app, request)` and `save_session(app, session, response)`. The session returned by `open_session` must be dictionary-like and provide the `SessionMixin` contract (`permanent`, `new`, `modified`, and `accessed` behavior). Returning `None` means the backend could not load a real session; Flask then creates the interface's null session. Null sessions support helpful read behavior but reject mutation by default, and are not saved.

`open_session` runs after the request context is pushed and before URL matching; `save_session` runs after response processing and before the request context is removed. The default secure-cookie implementation signs serialized data, adds `Vary: Cookie` when the session was accessed, writes only when modification or permanent-session refresh requires it, and deletes a modified empty session. A backend must consider synchronization: requests sharing one session can run concurrently, and Flask makes no guarantee about the order in which sessions are opened or saved beyond request processing order.

## Blueprints as deferred integration packages

A blueprint is a record of routes, hooks, error handlers, static resources, template resources, and CLI commands. It is not an application and cannot serve requests by itself. Register it during `init_app` with `app.register_blueprint(blueprint, **options)`. Registration applies the blueprint's recorded operations to that particular application and allows per-registration URL prefixes, subdomains, defaults, and names. This makes a blueprint a useful extension packaging boundary: define behavior once, defer binding to the application until factory setup, and register it more than once with distinct options when appropriate.

Blueprint-local `before_request`, `after_request`, and teardown hooks are scoped to requests routed to that blueprint. Use the app-level variants when an extension packaged as a blueprint must affect every request. Blueprint registration is setup-only; route and setup decorators are guarded against being called after setup has begun.

## Async adaptation: supported, but still WSGI

Flask can dispatch `async def` views, error handlers, and request hooks by detecting coroutine functions and adapting them through `async_to_sync`; the default implementation uses `asgiref`. This runs coroutine code in a thread rather than turning Flask into an event-loop-native ASGI framework. It preserves WSGI compatibility but adds thread/adaptation overhead and does not make synchronous extensions asynchronous. Extensions should use the same hook contracts and override `ensure_sync` or `async_to_sync` only when they deliberately provide a different execution strategy.

For an ASGI deployment, the WSGI-to-ASGI adapter is the server boundary; it does not change Flask's internal WSGI lifecycle or its context and extension contracts. Tests in `tests/test_async.py` cover async routes, class-based views, error handlers, and blueprint/app before-and-after hooks.

## Practical checklist

- Keep the extension instance app-independent; implement `init_app(app)` and use `current_app` later.
- Store per-application state in `app.extensions` under a unique key; use `g` only for context-scoped request/application data.
- Register all setup hooks, routes, blueprints, and configuration before serving requests.
- Put cleanup in teardown hooks, not in `after_request`.
- Wrap `app.wsgi_app` for WSGI middleware and configure proxy trust counts precisely.
- Implement both sides of a session backend and account for concurrent requests.
- Customize request/response behavior through the documented classes and JSON behavior through `json_provider_class` or `app.json`.
- Treat Flask async support as WSGI coroutine adaptation; use `WsgiToAsgi` when an ASGI server is required.

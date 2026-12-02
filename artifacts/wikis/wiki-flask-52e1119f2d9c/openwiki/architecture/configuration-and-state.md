---
type: "Reference"
title: "Configuration, Resources, Sessions, Templates, and JSON"
openwiki_generated: true
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T13:38:32.140Z
sources:
  - id: openwiki-source-282bac5c875d38895291b901
    resource: repo://docs/config.rst
  - id: openwiki-source-6b845b1d3efa50bed1e738df
    resource: repo://docs/templating.rst
  - id: openwiki-source-ae1a4321fad29b260ac46a97
    resource: repo://src/flask/app.py
  - id: openwiki-source-0f9964e87a4ec754e00c034b
    resource: repo://src/flask/config.py
  - id: openwiki-source-a423b0ce526025e0251f7f64
    resource: repo://src/flask/json/__init__.py
  - id: openwiki-source-671fb4986dd24781d58fa83d
    resource: repo://src/flask/json/provider.py
  - id: openwiki-source-647a6682b3a1b0a0b6b64b13
    resource: repo://src/flask/sansio/app.py
  - id: openwiki-source-6623def2bb58fc66c12d3d25
    resource: repo://src/flask/sessions.py
  - id: openwiki-source-2e2617ea2724b7dfe1f2bb02
    resource: repo://src/flask/templating.py
  - id: openwiki-source-81af13fa7982f0b3becf1286
    resource: repo://tests/test_config.py
  - id: openwiki-source-66f9bdfbd018181ae2f17579
    resource: repo://tests/test_json.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---


# Configuration, Resources, Sessions, Templates, and JSON

Flask's stateful subsystems meet at the application object. Configuration is a mutable `Config` mapping owned by the application; the instance directory is the usual boundary for deployment-specific files; the request context owns the current session; and the Jinja and JSON objects are application-scoped providers. Configure these before the first request, since the Jinja environment is cached on first access and setup changes after request handling are not consistently applied. See [the application model](application-model.md) for the surrounding application and context model.

## Configuration is layered, but order is explicit

`app.config` starts with Flask's built-in defaults and is a normal dictionary with helpers for loading values. `Config.from_object` imports a module or reads an object and copies only uppercase attributes, making it suitable for defaults. `from_pyfile` executes a Python file and reads it relative to the configuration root; `from_file` accepts a caller-supplied loader for formats such as JSON or TOML; and `from_envvar` resolves a filename from an environment variable. Later loads overwrite earlier keys, so a common safe arrangement is defaults in code, then a deployment-specific file or environment source.

`from_prefixed_env` is the structured environment layer: it considers variables such as `FLASK_DEBUG`, sorts them, strips the prefix, attempts `json.loads` (falling back to the original string), and interprets `__` as nested dictionary traversal. Missing files or an unset `from_envvar` variable raise by default; `silent=True` turns supported missing-file cases into `False`, rather than hiding arbitrary execution or parsing errors.

```mermaid
flowchart TD
    D["Flask default_config"] --> C["app.config Config"]
    O["from_object defaults"] --> C
    P["from_pyfile or from_file"] --> C
    E["from_envvar file"] --> P
    V["from_prefixed_env JSON values"] --> C
    C --> A["app and extensions read settings"]
```

*Configuration sources are applied explicitly to the application's mutable `Config`; later values win.*

The security-sensitive defaults deserve deliberate review:

- `SECRET_KEY` defaults to `None`; it must be a long, unpredictable secret for the built-in session cookie. Never commit or disclose it. `SECRET_KEY_FALLBACKS` can temporarily accept old keys for rotation, but each extra key adds unsigning work and should be removed after the migration window.
- The default session cookie is named `session`, is `HttpOnly`, is not `Secure`, has no `Domain` or `SameSite` restriction, and lasts 31 days only when `session.permanent` is true. In HTTPS production, set the cookie policy appropriate to the deployment, including `SESSION_COOKIE_SECURE` and usually `SESSION_COOKIE_SAMESITE`.
- `DEBUG` is not a normal late configuration switch: use `flask --app ... run --debug` so it is known early, and never enable the interactive debugger in production. `TESTING` propagates exceptions and changes extension behavior for tests.

### Application and instance-relative files

Flask detects `root_path` from the import name and defaults the template and static folders to `templates` and `static` under that root. It also finds an `instance_path` (normally an `instance` directory next to the package or module; installed packages use a platform-appropriate sibling location). An explicitly supplied instance path must be absolute. `instance_relative_config=True` makes relative configuration filenames resolve from the instance directory rather than the package root, which keeps secrets and machine-specific settings outside installed application code.

The resource boundary is intentional: `open_resource` reads files relative to the application root, while `open_instance_resource` reads relative to `instance_path` and permits writing. Do not treat an instance-relative path as untrusted input without applying the application's own path and authorization rules.

## Sessions: request-time contract and signed-cookie implementation

At the start of request processing, Flask calls `app.session_interface.open_session(app, request)` after pushing the request context and before URL matching. At the end, after the response is generated and before context removal, it calls `save_session`; null sessions are not saved. A custom interface must return a dictionary-like object with the `SessionMixin` contract, or return `None` to request a `NullSession`. Implementations must also account for concurrent requests sharing a session: Flask gives no ordering guarantee between requests' open and save operations, so a server-side store may need synchronization.

```mermaid
sequenceDiagram
    participant Req as Request context
    participant SI as SessionInterface
    participant Store as Cookie or server store
    participant View as View and response
    Req->>SI: open_session(app, request)
    SI->>Store: load session state
    Store-->>SI: mapping or no session
    SI-->>Req: SessionMixin or NullSession
    Req->>View: dispatch request
    View-->>Req: response
    Req->>SI: save_session(app, session, response)
    SI->>Store: set or delete state
```

*The session interface brackets request dispatch; the backing store is replaceable.*

The default `SecureCookieSessionInterface` serializes the mapping with Flask's tagged JSON serializer and signs it with `itsdangerous` using `SECRET_KEY` (and configured fallbacks). The browser holds the payload, so this is integrity protection, not server-side secrecy: do not put confidential data in the cookie. A missing key makes `open_session` return `None`; the resulting `NullSession` permits reads but raises a helpful `RuntimeError` on mutation. A missing or bad signature produces a fresh empty secure-cookie session rather than trusting the value.

`SecureCookieSession` tracks top-level mutations and access. A changed non-empty session is written; a changed empty session deletes the cookie; an accessed session adds `Vary: Cookie`. Nested mutable values are not automatically detected, so code that mutates a nested dictionary must set `session.modified = True`. Permanent sessions use `PERMANENT_SESSION_LIFETIME` for expiry, and `SESSION_REFRESH_EACH_REQUEST` controls whether an otherwise unchanged permanent cookie is refreshed.

Extensions can replace `app.session_interface`, but should implement only the required `open_session` and `save_session` methods unless they need different null-session, cookie, or expiration behavior. See [extensions and middleware](../integrations/extensions-and-middleware.md) for extension ownership boundaries.

## Jinja loading, context, and escaping

The cached `app.jinja_env` is built from `jinja_options`. Flask supplies a dispatching loader that searches the application loader first and then registered blueprint loaders; `list_templates` combines those loaders. The environment installs Flask globals (`url_for`, `get_flashed_messages`, `config`, `request`, `session`, and `g`) and uses `update_template_context` to merge context processors while preserving explicitly supplied view values. Rendering sends `before_render_template` and `template_rendered` signals. `stream_template` retains the request context while the generator runs.

The default autoescape selector enables escaping for `.html`, `.htm`, `.xml`, `.xhtml`, and `.svg` filenames, and for source strings with no filename. This is a security boundary against HTML injection, not a substitute for validating data. Use `Markup` or `|safe` only for content whose HTML safety is established; disabling autoescape requires the same care. Template loading can be diagnosed with `EXPLAIN_TEMPLATE_LOADING`, and reload behavior follows `TEMPLATES_AUTO_RELOAD` or debug mode.

## JSON is an application provider, not just a module utility

`app.json` is instantiated from `json_provider_class` during application construction. The default provider delegates to Python's `json` and additionally serializes dates and datetimes as HTTP-date strings, UUIDs and decimals as strings, dataclasses as dictionaries, and objects exposing `__html__` as their HTML string. `json.dumps`, `loads`, `dump`, and `load` use the current application's provider when an application context exists; outside one, they fall back to Python's JSON functions with Flask's default conversion.

`jsonify` and automatic dict/list view responses call `app.json.response`, which sets the JSON mimetype. The default response is compact unless debug formatting is active (or `compact=False`), and ends with a newline. The provider also supplies Jinja's `tojson` serialization function, keeping template JSON behavior aligned with application JSON behavior.

```mermaid
flowchart TD
    F["flask.json or jsonify"] --> Ctx{"application context?"}
    Ctx -->|yes| J["current_app.json provider"]
    Ctx -->|no| Py["Python json fallback"]
    J --> D["dumps or loads"]
    J --> R["response application/json"]
    J --> T["Jinja tojson policy"]
```

*JSON convenience functions delegate to the active application's provider when one is available.*

To change JSON behavior, subclass `JSONProvider` and implement at least `dumps` and `loads`, set `Flask.json_provider_class` on a subclass, or assign an already-created provider instance to `app.json`. A provider owns serialization policy; callers should not assume that replacing it preserves the default date, UUID, dataclass, HTML, sorting, or ASCII behavior.

## Focused verification

The configuration tests cover object, Python-file, JSON/TOML-file, environment-variable, prefixed JSON environment, nested environment, mapping, and missing-file behavior (`tests/test_config.py`). Template tests verify context processors, request-standard context, escaping and `Markup`, string-template behavior, filters, and streaming (`tests/test_templating.py`). JSON tests verify provider settings, request parsing, response mimetypes, supported extra types, and the Jinja `tojson` bridge (`tests/test_json.py`). The session-interface test demonstrates that a replacement interface can participate in request setup and explicitly trigger URL matching when its backend needs the endpoint (`tests/test_session_interface.py`).

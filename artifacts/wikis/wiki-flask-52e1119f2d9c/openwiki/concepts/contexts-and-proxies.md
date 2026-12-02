---
type: runtime concept
title: Application and Request Context Semantics
description: Explains how Flask binds application and request state to the current execution context, how the current_app, g, request, and session proxies resolve, and how nesting, copying, teardown, and out-of-context failures behave.
tags: [Flask, contexts, proxies, request lifecycle, sessions]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T13:38:32.140Z
sources:
  - id: openwiki-source-6b90ebdf03e64118189a18f6
    resource: repo://docs/appcontext.rst
  - id: openwiki-source-b51ccff5d42140cdde24c43e
    resource: repo://docs/reqcontext.rst
  - id: openwiki-source-ae1a4321fad29b260ac46a97
    resource: repo://src/flask/app.py
  - id: openwiki-source-4156e74a01a89a62b8027d95
    resource: repo://src/flask/ctx.py
  - id: openwiki-source-bc702279b7cca2cd07533723
    resource: repo://src/flask/globals.py
  - id: openwiki-source-6623def2bb58fc66c12d3d25
    resource: repo://src/flask/sessions.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---

# Application and Request Context Semantics

Flask exposes request-time state without requiring every function to accept an
`app` or `request` argument. The mechanism is two related context stacks backed
by Python `contextvars`: an **application context** owns the selected Flask app
and its `g` namespace; a **request context** owns one request, its URL state,
and its session. Werkzeug `LocalProxy` objects make that state look like
ordinary globals while resolving it for the current execution context.

This is distinct from the application object itself. Configuration, routes, and
extensions belong to the `Flask` instance; context state is temporary and
scoped to an active execution. For the broader dispatch sequence, see
[Request Runtime](../architecture/request-runtime.md) and
[Request Lifecycle](../workflows/request-lifecycle.md).

## What is proxied, and what owns the state?

| Public name | Proxy target | State owner and meaning |
| --- | --- | --- |
| `current_app` | `AppContext.app` | The `Flask` application handling the current activity. |
| `g` | `AppContext.g` | A per-application-context namespace for cached resources and other temporary data. |
| `request` | `RequestContext.request` | The `Request` created from the WSGI environment. |
| `session` | `RequestContext.session` | A dict-like session opened for this request by the app's `SessionInterface`. |
| `app_ctx` | The current `AppContext` | The context object itself, rather than only its app. |
| `request_ctx` | The current `RequestContext` | The context object itself, useful for advanced context operations. |

All six names are `LocalProxy` instances in `flask.globals`; `current_app` and
`g` resolve through the app `ContextVar`, while `request` and `session` resolve
through the request `ContextVar`. The underlying objects are therefore not
safe to identify with `type(current_app)` or to pass as a concrete object when
a receiver needs the actual app. Use
`current_app._get_current_object()` (and the corresponding proxy method for
other proxies) when an extension, signal, or background operation needs the
real object.

`g` is not a process-wide global and is not a persistence store. Each
`AppContext` constructs a fresh `app_ctx_globals_class` instance, so values
placed on `g` disappear when that context ends. This makes it appropriate for
request-local resource caching, such as one database connection per context,
paired with an `@app.teardown_appcontext` cleanup handler. Use `session` or a
database for data that must survive a request.

## How a request binds the contexts

`Flask.wsgi_app` creates a `RequestContext`, pushes it, dispatches the request,
returns the response to WSGI, and pops the context in `finally`. Pushing a
request first ensures an app context for the same app: if no matching app
context is already topmost, `RequestContext.push()` creates and pushes one.
It then binds the request context, opens the session, and matches the URL.
Session loading intentionally occurs before URL matching, so custom session
interfaces and URL converters can use the session; `open_session` may return
`None`, in which case Flask installs a `NullSession`.

The normal dispatch order is: context push; session open and URL match; before
handlers and the view; response processing and `after_request`; session save;
request teardown; request pop; application teardown; app pop. Session saving
happens while the request context is still active, before it is removed. The
default secure-cookie implementation adds `Vary: Cookie` when the session was
accessed, writes a cookie only when required, and deletes a modified empty
session.

```mermaid
sequenceDiagram
    participant W as WSGI server
    participant A as Flask.wsgi_app
    participant R as RequestContext
    participant C as AppContext
    participant D as Dispatch
    participant T as Teardown
    W->>A: call environ
    A->>R: create and push
    R->>C: push app context if needed
    R->>R: open_session then match_request
    R->>D: dispatch while proxies resolve
    D->>D: before, view, after, save_session
    A->>R: pop request context
    R->>T: teardown_request
    R->>C: pop owned app context
    C->>T: teardown_appcontext
    A-->>W: response bytes
```

*The request context owns request teardown; an app context created for that
request is popped afterward and owns application teardown.*

An already-active app context for the same app is reused rather than pushed by
the request. This is why an explicitly wrapped `with app.app_context():` can
contain a request without causing an extra app teardown. A request for a
different app, however, gets its own app context and temporarily changes the
proxy targets.

## Nesting, copying, and execution isolation

Contexts are nested by `ContextVar` tokens. The top bound context wins, so an
advanced application can temporarily push another app or request for an
internal redirect or chained application, then pop it to restore the previous
proxy target. Pops must be properly nested: Flask asserts if the context being
popped is not the current one. Each app-context push records a token, and
teardown runs only on the final pop for that context object; likewise, request
teardown runs on the final push/pop pair.

Context isolation follows the current Python execution context (thread,
coroutine, or greenlet integration), not a universal process global. A request
proxy cannot simply be handed to another thread: that execution context has no
binding. `RequestContext.copy()` creates a new context using the **same
`Request` object** and current session, so it is suitable for moving work to a
greenlet or similar execution context, but sharing the request object across
threads requires synchronization. `copy_current_request_context` captures that
copy when the decorator is applied and pushes it around the decorated call.
The copied context has its own push/pop lifecycle; it does not extend the
original request's lifetime or make request teardown resources safe after they
have been closed.

For safe background work, extract ordinary values or pass the underlying
objects explicitly, and arrange resource ownership independently. Context
copying is a binding convenience, not a concurrency or database-connection
primitive.

## Teardown and lifetime guarantees

`teardown_request` callbacks run immediately before the final request-context
pop. `teardown_appcontext` callbacks run immediately before the final
app-context pop. During a normal request, request teardown therefore precedes
application teardown. Both are invoked for manually pushed contexts and even
when dispatch raised an unhandled exception; the exception (or `None`) is
passed to the callbacks. If an exception is handled by an error handler, the
teardown receives `None` because dispatch has converted the failure to a
response.

Teardown callbacks are cleanup hooks, not a continuation of dispatch: their
return values are ignored and they should tolerate partial initialization and
avoid raising new exceptions. A test client used as a context manager can
preserve request and app contexts after a response so assertions can inspect
`request` and `g`, but teardown may already have closed resources; the contexts
are finally popped when the client block exits.

CLI commands registered with `@app.cli.command()` also receive an application
context, but no request context. Conversely, `with app.app_context()` provides
`current_app` and `g` but not `request` or `session`; use
`app.test_request_context(...)` or the test client when request state is
needed. The context constructors are normally managed by Flask rather than
called directly.

## Failures outside an active context

Accessing `current_app`, `g`, or app-dependent helpers without an app context
raises `RuntimeError: Working outside of application context.` Accessing
`request` or `session` without a request context raises
`RuntimeError: Working outside of request context.` These errors are useful
signals that code is running at import time, in a worker with no copied
context, or in a test that did not establish its fixture context.

Prefer moving app-dependent initialization into an app factory's explicit
`with app.app_context():` block, a view, or a CLI command. In tests, use the
test client for end-to-end behavior or `app.test_request_context()` for a
focused request. Code that is intentionally usable both inside and outside a
request can check `has_app_context()` or `has_request_context()` rather than
probing a proxy and catching its failure.

## Sessions as a request boundary

`session` is a proxy, but the session object is request-owned state. On the
first push of a request context, Flask calls `app.session_interface.open_session(app, request)`; if it cannot provide one, Flask substitutes the configured null
session. During response processing, Flask calls `save_session` unless the
session is null. The interface is therefore the extension boundary for cookie,
server-side, or other session storage implementations: implement
`open_session` and `save_session`, and treat concurrent requests for one
session as potentially unordered.

With the default `SecureCookieSession`, top-level mapping changes mark the
session modified. Mutating a nested mutable value does not automatically mark
it modified, so applications must set `session.modified = True` in that case.
Without an application secret key, the default interface falls back to a
readable `NullSession` whose writes raise a helpful `RuntimeError`.

See [Extensions and Middleware](../integrations/extensions-and-middleware.md)
for extension boundaries and [Test Strategy](../testing/test-strategy.md) for
context-aware testing patterns.

## Focused implementation checks

The context contract is covered by tests that verify:

- app and request proxies are bound inside a context and unbound afterward;
- `g` behaves as a per-context namespace and app teardown receives the correct
  exception;
- teardown runs on manual pops and in the expected request-then-app order;
- copied request contexts preserve the request and session for greenlet work;
- a failing session opener still leaves no request or app context behind; and
- a custom session interface can match the request before using its endpoint.

These tests are especially valuable when changing context push/pop ordering,
session hooks, teardown behavior, or proxy implementation.

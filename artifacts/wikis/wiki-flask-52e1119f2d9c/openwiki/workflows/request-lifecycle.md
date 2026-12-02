---
type: runtime workflow
title: End-to-End Request and Response Workflow
description: Traces how Flask turns a WSGI environ into a response, including context and session setup, routing, preprocessing, dispatch, finalization, persistence, signals, and teardown. Separates routing failures, handled and unhandled exceptions, and failures while finalizing or iterating a response.
tags: [Flask, request lifecycle, WSGI, contexts, sessions, error handling]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T13:38:32.140Z
sources:
  - id: openwiki-source-08078cf0826c6a1bfba1b577
    resource: repo://docs/errorhandling.rst
  - id: openwiki-source-ae1a4321fad29b260ac46a97
    resource: repo://src/flask/app.py
  - id: openwiki-source-4156e74a01a89a62b8027d95
    resource: repo://src/flask/ctx.py
  - id: openwiki-source-6623def2bb58fc66c12d3d25
    resource: repo://src/flask/sessions.py
  - id: openwiki-source-19061ad4184e1ec6e2a8a461
    resource: repo://src/flask/signals.py
  - id: openwiki-source-f81ee369a1f42526ef7c9f4f
    resource: repo://tests/test_basic.py
  - id: openwiki-source-e735944b37f08440ceccaeb0
    resource: repo://tests/test_reqctx.py
  - id: openwiki-source-348912dd3d0e7f05ba63cd33
    resource: repo://tests/test_signals.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---

# End-to-End Request and Response Workflow

Flask's request lifecycle is split between the WSGI boundary in `Flask.wsgi_app`, request dispatch in `full_dispatch_request`, and cleanup owned by `RequestContext.pop`. The [request runtime](../architecture/request-runtime.md) and [contexts and proxies](../concepts/contexts-and-proxies.md) pages explain the surrounding architecture; this page focuses on the observable ordering and failure behavior of one request.

## The normal path

The WSGI server calls `Flask.__call__`, which delegates to `wsgi_app(environ, start_response)`. `wsgi_app` creates a `RequestContext` from the environ and pushes it. Pushing first establishes an `AppContext` when the correct one is not already active, then binds the request context. It opens the session while the request context is available and only then matches the URL. This ordering lets a custom `open_session` implementation and custom URL converters use request/session state.

Once the context is pushed, `full_dispatch_request` sends `request_started`, runs preprocessing, and dispatches the request if preprocessing did not already return a response. Preprocessing runs URL-value preprocessors followed by `before_request` functions (blueprint functions and application functions in Flask's registered ordering). A non-`None` value from a `before_request` function short-circuits the view and becomes the response value.

Dispatch raises a stored routing exception if matching recorded one; otherwise it invokes the matched view, including Flask's automatic `OPTIONS` response when applicable. The view, a short-circuiting preprocessor, or an error handler may return a string, bytes, mapping, tuple, `Response`, or another supported response value. `finalize_request` converts that value with `make_response`, applies response postprocessing, saves the session, and then sends `request_finished`.

Postprocessing has a strict local order:

1. Functions registered with `after_this_request` run first, in the order stored on the request context.
2. `after_request` functions run next, in reverse registration order, with blueprint and application scopes considered by `process_response`.
3. `session_interface.save_session` runs after those functions and before `request_finished`; it is skipped for a null session.
4. `request_finished` receives the final response.

Only after the response has been handed to the WSGI server does the `finally` block pop the request context. The pop runs `teardown_request` functions and sends `request_tearing_down`, unbinds the request, closes the request if it has `close`, and then pops an app context created for this request. App-context teardown runs `teardown_appcontext`, sends `appcontext_tearing_down`, unbinds the app context, and sends `appcontext_popped`.

```mermaid
sequenceDiagram
    participant Server as WSGI server
    participant App as Flask.wsgi_app
    participant Ctx as RequestContext
    participant Sess as SessionInterface
    participant Dispatch as Dispatch and handlers
    participant Resp as Response finalization
    participant Signals as Flask signals

    Server->>App: call environ and start_response
    App->>Ctx: create and push
    Ctx->>Ctx: create or reuse AppContext
    Ctx->>Sess: open_session
    Ctx->>Ctx: match_request
    App->>Signals: request_started
    App->>Dispatch: preprocess_request
    Dispatch->>Dispatch: URL preprocessors and before_request
    Dispatch->>Dispatch: view or automatic OPTIONS
    Dispatch-->>App: return value
    App->>Resp: make_response and process_response
    Resp->>Resp: after_this_request then after_request
    Resp->>Sess: save_session
    Resp->>Signals: request_finished
    Resp-->>Server: response iterable and start_response
    App->>Ctx: pop request context
    Ctx->>Signals: request_tearing_down
    Ctx->>Ctx: pop AppContext
    Ctx->>Signals: appcontext_tearing_down then appcontext_popped
```

*The normal sequence shows that session saving precedes `request_finished`, while request and app teardown follow the WSGI response call.*

## Routing failures

`RequestContext.__init__` can capture an `HTTPException` from URL-adapter creation as `request.routing_exception`; `match_request` likewise stores matching failures such as `NotFound`, `MethodNotAllowed`, or a redirect. Matching happens after session opening. `dispatch_request` raises the stored routing exception, so routing failures enter the same `full_dispatch_request` exception branch as other dispatch failures.

`handle_user_exception` treats an `HTTPException` specially and delegates to `handle_http_exception`. Flask looks up an applicable handler by HTTP code and exception class hierarchy; without a handler, the HTTP exception itself is a valid response. Blueprint handlers can take precedence for errors raised while handling a blueprint request, but a 404 produced before a blueprint can be identified cannot be handled by that blueprint. Internal `RoutingException` objects used for routing actions such as slash redirects are returned without being passed through user error handlers.

## Handled exceptions

Exceptions raised by a URL preprocessor, `before_request`, the view, or an error handler selected by `handle_user_exception` are candidates for a registered error handler. The handler receives the exception and returns a response value. Flask then calls the ordinary `finalize_request` path: conversion, `after_this_request`, `after_request`, session save, and `request_finished` all still occur.

An error handler's returned response must carry the desired status when it returns a plain value; registering a handler does not automatically apply the status code of the exception to an unrelated response. A handler can itself fail. Such a failure is treated as an unhandled exception and goes through `handle_exception`.

## Unhandled exceptions

If no handler handles an exception, `wsgi_app` catches it outside `full_dispatch_request` and calls `handle_exception`. That method always sends `got_request_exception` first. With `PROPAGATE_EXCEPTIONS` enabled (including the default behavior implied by testing or debug mode), it re-raises instead of generating a response. Otherwise it logs the original exception, creates an `InternalServerError` whose `original_exception` points at it, and looks up a handler for 500. The resulting 500 response is finalized in safe mode, so response-processing failures during this recovery finalization are logged rather than replacing the original failure.

When recovery succeeds, `after_request`, session persistence, and `request_finished` are performed for the generated 500 response. The context is still popped in `wsgi_app`'s `finally` block, and teardown receives the unhandled exception unless `should_ignore_error` elects to clear it. Teardown is deliberately guaranteed even when dispatch raises; a teardown function that raises can replace the original exception while context cleanup continues through `finally` blocks.

## Response-finalization and response-iteration failures

There are two distinct late failure points:

- **Finalization failure:** `make_response`, an `after_this_request` function, an `after_request` function, or `save_session` can fail. During ordinary dispatch, `finalize_request` re-raises, so `wsgi_app` routes it through `handle_exception`. During finalization of an error response (`from_error_handler=True`), Flask logs the failure and suppresses it; the partially finalized response is still returned and `request_finished` is not sent if processing failed before that signal.
- **WSGI response-call or iteration failure:** after finalization returns, `wsgi_app` evaluates `response(environ, start_response)`. A failure there is outside the `full_dispatch_request`/`handle_exception` recovery around finalization. The `finally` block still performs context teardown, but the exception propagates to the WSGI server; it is not converted into a second Flask 500 response. If the iterable fails later during server iteration, that failure is likewise outside Flask's response-call try block.

This distinction matters operationally: `request_finished` means Flask completed response processing, not that the server successfully transmitted every body byte. Teardown signals are cleanup hooks and can run after either a successful response or an exception.

## Session ownership and extension points

`RequestContext.push` calls the configured `session_interface.open_session` once for the first push. If it returns `None`, Flask creates the interface's null session; null sessions are not saved. The default `SecureCookieSessionInterface` loads a signed cookie using `secret_key`, treats a missing or invalid cookie as a new session, and writes or deletes the cookie according to access and modification state. A session may be read by URL converters, handlers, and response hooks, but it is persisted only in `process_response` after response hooks have run.

A custom session interface must implement `open_session` and `save_session`, and should account for concurrent requests: Flask does not guarantee the order in which separate requests for the same session open or save their backing-store state. Custom applications can also override `RequestContext.match_request`, `Flask.ensure_sync`, `Flask.make_response`, `Flask.process_response`, and error-handling methods, but changing them can change the ordering guarantees described here.

## Tests that pin the contract

Focused tests demonstrate the contract rather than merely testing individual symbols:

- `tests/test_signals.py::test_request_signals` verifies `request_started`, the before handler, the view, the after handler, and `request_finished` ordering.
- `tests/test_signals.py::test_request_exception_signal` verifies `got_request_exception` for an unhandled view exception; `test_appcontext_tearing_down_signal` verifies teardown still receives the exception.
- `tests/test_reqctx.py::test_session_error_pops_context` verifies a session-opening failure becomes a 500 and both request and app contexts are popped.
- `tests/test_reqctx.py::test_teardown_on_pop` verifies request teardown occurs when a context is popped.
- `tests/test_basic.py::test_request_dispatching` and the automatic `OPTIONS` tests verify routing, method failures, and dispatch behavior.

The key invariant is that request-local and app-local state does not leak past the matching context pop, even when session opening, dispatch, error handling, or response processing fails.

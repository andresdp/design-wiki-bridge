---
type: runtime workflow
title: Error Handling, Logging, and Teardown Workflow
description: Explains how Flask distinguishes HTTP exceptions from ordinary user failures, selects blueprint and application error handlers, applies propagation and debug/testing configuration, logs and converts unhandled failures, and cleans up request and application contexts.
tags: [error-handling, exceptions, logging, teardown, request-lifecycle, blueprints]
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
  - id: openwiki-source-6ff8f2fec7f150318dacc40a
    resource: repo://src/flask/logging.py
  - id: openwiki-source-647a6682b3a1b0a0b6b64b13
    resource: repo://src/flask/sansio/app.py
  - id: openwiki-source-f81ee369a1f42526ef7c9f4f
    resource: repo://tests/test_basic.py
  - id: openwiki-source-98aed3e5582bedc3bc973a2f
    resource: repo://tests/test_logging.py
  - id: openwiki-source-16b3095b0424565b5a9ab034
    resource: repo://tests/test_regression.py
  - id: openwiki-source-f8fbdb5e169c24c269697624
    resource: repo://tests/test_user_error_handler.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T13:38:32.140Z" }
---

# Error Handling, Logging, and Teardown Workflow

Flask handles failures in two layers. A view or request hook can raise a
Werkzeug `HTTPException` (such as `NotFound`, `MethodNotAllowed`, or
`BadRequest`), which already represents an HTTP response. It can also raise an
ordinary application exception such as `KeyError` or `ZeroDivisionError`. Both
enter request exception handling, but an unhandled ordinary exception is
ultimately represented as `InternalServerError` (HTTP 500). A handler's return
value is still finalized like a view return value; registering a handler does
not automatically set the response status, so a handler returning a body must
supply the appropriate status when needed.

This workflow is separate from the broader [request lifecycle](request-lifecycle.md):
`after_request` functions modify a response during finalization, while
`teardown_request` and `teardown_appcontext` run when contexts are being
popped and are for cleanup, not response generation.

## End-to-end decision flow

```mermaid
flowchart TD
    Start["Request preprocessing or view raises"] --> Kind{"HTTPException?"}
    Kind -->|yes| Trap{"Trapped by HTTP exception configuration?"}
    Trap -->|no| HTTP["Find HTTP handler"]
    Trap -->|yes| User["Treat as user exception"]
    Kind -->|no| User["Find user exception handler"]
    HTTP --> Found{"Handler found?"}
    User --> Found
    Found -->|yes| Handler["Call most specific handler"]
    Found -->|no for HTTP| HTTPResponse["Return HTTP exception response"]
    Found -->|no for user| Prop{"PROPAGATE_EXCEPTIONS true?"}
    Prop -->|yes| Raise["Reraise to debugger or server"]
    Prop -->|no| Log["Send signal and log exception"]
    Log --> Convert["Create InternalServerError with original_exception"]
    Convert --> FiveHandler{"500 handler found?"}
    FiveHandler -->|yes| Handler500["Call 500 handler"]
    FiveHandler -->|no| Finalize["Finalize response safely"]
    Handler --> Finalize
    Handler500 --> Finalize
    HTTPResponse --> Finalize
    Finalize --> Cleanup["Pop request context and run teardown"]
    Raise --> Cleanup
```

*The flow shows handler selection, propagation, logging, 500 conversion, response finalization, and context cleanup.*

## Handler lookup and scope

`full_dispatch_request` wraps preprocessing and dispatch in a `try`/`except`.
It sends caught failures to `handle_user_exception`; HTTP exceptions that are
not trapped are delegated to `handle_http_exception`. Routing exceptions used
internally for actions such as slash redirects are returned unchanged rather
than passed through application error handlers.

Handlers can be registered with `errorhandler` or
`register_error_handler` for an exception class or a known HTTP status code.
Lookup is deliberately ordered:

1. For an HTTP exception with a code, search the active blueprint's code
   handlers, then the application's code handlers.
2. Search the active blueprint's class handlers, then application class
   handlers.
3. Within each map, walk the exception class MRO and choose the first match.

Thus a blueprint handler is preferred for a request handled by that blueprint,
and a handler for `ConnectionRefusedError` wins over one for its
`ConnectionError` base class. A blueprint cannot own a routing `404`, because
routing fails before Flask has determined a blueprint. A generic
`HTTPException` handler is useful for converting HTML errors to JSON, but it
also receives routing-generated `404` and `405` errors; an `Exception` handler
catches every otherwise-unhandled failure, including HTTP exceptions, unless a
more specific HTTP handler wins.

The handler receives the exception instance and its return value proceeds
through normal response conversion and `after_request` processing. In the 500
fallback, Flask passes the handler an `InternalServerError`; for an unhandled
exception, its `original_exception` points to the underlying failure. An
explicit `abort(500)` has no underlying exception, so that attribute is absent
or `None`.

## Propagation, debug behavior, and logging

For an unhandled exception, `handle_exception` first emits the
`got_request_exception` signal. It reads `PROPAGATE_EXCEPTIONS`; when that
setting is `None`, it derives propagation from `testing` or `debug`. If
propagation is enabled, Flask reraises the active exception, allowing the
interactive debugger or test code to observe it. Otherwise it logs the
original traceback with `app.logger`, constructs `InternalServerError`, looks
up a 500 handler, and finalizes the resulting response.

The default logger is named after the application import name. Flask adds a
stream handler when no handler in the logger's propagation chain can handle
its effective level; the handler writes to the request's `wsgi.errors` stream
when a request is active, otherwise to `sys.stderr`. The default format is
`[%(asctime)s] %(levelname)s in %(module)s: %(message)s`. Debug mode also sets
an otherwise-unset application logger to `DEBUG`. In production-style
(non-propagating) operation, the expected observable behavior is therefore a
logged traceback and a generic 500 response unless a 500 handler changes it.

`TRAP_HTTP_EXCEPTIONS` causes HTTP exceptions raised by user code to remain in
the regular exception path instead of invoking their HTTP handler.
`TRAP_BAD_REQUEST_ERRORS` provides the narrower bad-request behavior; in debug
mode an unset value also traps `BadRequestKeyError` so its diagnostic can be
shown. These trapping settings should not be confused with
`PROPAGATE_EXCEPTIONS`: trapping changes HTTP exception classification, while
propagation controls what happens after no user handler handles a failure.

## Finalization is not teardown

`finalize_request` converts the view or handler return value to a response,
runs `process_response` (including `after_request` callbacks and session
saving), and emits `request_finished`. When finalizing a default 500, Flask
uses a safe error mode: a failure in response processing is logged and ignored
rather than replacing the already-failing response. This is why
`after_request` processing still runs for the default 500 path. It is not a
cleanup guarantee: callbacks that release resources belong in teardown hooks.

When the request context is popped, Flask calls `do_teardown_request` before
closing the request and unbinding it. It invokes blueprint and application
`teardown_request` functions in reverse registration order, then emits
`request_tearing_down`. If the dispatch exception was not handled, every
teardown function receives the same original exception; if an error handler
handled it, teardown receives `None`. Return values are ignored. Teardown
functions must therefore be defensive and should catch and log failures in
cleanup code rather than raising new exceptions.

If the request owns the application context, that context is popped afterward.
`do_teardown_appcontext` invokes `teardown_appcontext` functions in reverse
registration order and emits `appcontext_tearing_down`. These hooks also run
for manually managed application contexts, not only requests. A test client
can delay context popping to keep context locals available, but teardown may
already have closed resources; preserved context access is not a promise that
resources remain open.

```mermaid
sequenceDiagram
    participant Dispatch as Request dispatch
    participant Final as Response finalizer
    participant Req as Request context
    participant AppCtx as Application context
    Dispatch->>Final: return response or handled error
    Final->>Final: process after_request and session
    Final-->>Dispatch: finalized response
    Dispatch->>Req: pop context
    Req->>Req: teardown_request callbacks
    Req->>Req: close request and unbind
    Req->>AppCtx: pop owned app context
    AppCtx->>AppCtx: teardown_appcontext callbacks
```

*The sequence distinguishes response postprocessing from request and application context cleanup.*

## Extension and operational guidance

Use a specific exception or HTTP status handler when the application can
recover or needs a stable client representation. Preserve an HTTP exception's
status and headers when converting it to another format (for example, use its
`get_response()` when producing JSON). Avoid a catch-all `Exception` handler
unless it deliberately passes through `HTTPException` instances and returns a
500 status for ordinary failures.

For observability, configure the normal Python logging chain or an error
aggregator rather than relying on users seeing the generic page. The
`got_request_exception` signal is the instrumentation boundary for failures
that reach the unhandled-exception path; a handled exception does not become a
logged 500 merely because it was raised. Middleware and extensions should also
respect the distinction: response mutation belongs in finalization hooks,
resource release in teardown hooks, and exception presentation in error
handlers.

## Focused test expectations

The behavior is covered by tests that are useful when changing this workflow:

- `tests/test_user_error_handler.py` verifies class-MRO specificity, code and
  class aliases for 500, blueprint precedence, generic handlers, and the
  `original_exception` contract.
- `tests/test_logging.py` verifies logger setup, `wsgi.errors` routing, and
  that an unhandled view exception produces a 500 plus a traceback log.
- `tests/test_basic.py` verifies teardown on success and failure, ignored
  teardown return values, the original exception passed to every teardown
  callback, and callback ordering.
- `tests/test_regression.py` exercises an abort redirect followed by a custom
  user exception, confirming that normal routing and user handler lookup remain
  independent.

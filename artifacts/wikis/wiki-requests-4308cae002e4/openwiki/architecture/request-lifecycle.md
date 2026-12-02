---
type: architecture concept
title: Request Lifecycle and Control Flow
description: Explains how Requests turns module-level helper calls and Session state into prepared HTTP messages, transport responses, hooks, cookies, redirects, and final Response objects. Covers preparation order, streaming, redirect safety, and failure propagation.
tags: [requests, lifecycle, sessions, redirects, hooks, cookies, streaming]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-837988865e770021aeec46db
    resource: repo://src/requests/adapters.py
  - id: openwiki-source-2e04105ba5c51dbb7512e6b4
    resource: repo://src/requests/api.py
  - id: openwiki-source-b8c44f948ed4481d1a909d2b
    resource: repo://src/requests/hooks.py
  - id: openwiki-source-5f245c6155f7a25871e9633a
    resource: repo://src/requests/models.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
  - id: openwiki-source-4bbf752e83b8c72d15784086
    resource: repo://tests/test_hooks.py
  - id: openwiki-source-cd18d777380f9d4408625f1a
    resource: repo://tests/test_lowlevel.py
  - id: openwiki-source-df7e6372695c1f87d35d072b
    resource: repo://tests/test_requests.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Request Lifecycle and Control Flow

Requests has two closely related entry paths. The module-level helpers (`get`, `post`, `head`, and the other verbs) create a short-lived `Session`; an explicitly created `Session` instead keeps defaults, cookies, adapters, and connection pools across calls. Both paths converge on `Session.request`, then on a `PreparedRequest`, an adapter, and a `Response`. The module-level path closes its temporary session after the call, while a caller-owned session remains available until `close()` or context-manager exit.

This page complements [Session and transport](session-transport.md), which focuses on adapter selection and the transport boundary, and [the request/response model](../concepts/request-response-model.md), which describes the public objects.

## End-to-end sequence

```mermaid
sequenceDiagram
    participant Caller
    participant API as Module API
    participant Session
    participant Request
    participant Prep as PreparedRequest
    participant Adapter
    participant Hooks
    participant Response

    Caller->>API: get or post with URL and options
    API->>Session: create temporary Session
    API->>Session: request(method, URL, kwargs)
    Session->>Request: construct caller Request
    Session->>Session: merge session, request, and environment settings
    Session->>Prep: prepare_request(Request)
    Prep->>Prep: method, URL, headers, cookies, body, auth, hooks
    Session->>Adapter: send(PreparedRequest)
    Adapter-->>Response: build transport Response
    Session->>Hooks: dispatch response hooks
    Hooks-->>Session: original or hook-replaced Response
    Session->>Session: extract response cookies
    alt redirects enabled and response redirects
        Session->>Session: consume and close prior response
        Session->>Prep: copy, resolve URL, method, auth, proxy, cookies
        Session->>Adapter: send redirected PreparedRequest
        Adapter-->>Response: next Response
        Session->>Hooks: dispatch hooks for redirected response
        Session->>Session: extract cookies and repeat if needed
    else no redirect following
        Session->>Session: store next PreparedRequest when available
    end
    alt stream disabled
        Session->>Response: consume content
    else stream enabled
        Session-->>Caller: Response with live raw stream
    end
    Session-->>Caller: final Response
    API-->>Caller: close temporary Session
```

*The sequence shows the normal call path; adapter errors and hook exceptions propagate rather than being converted into a successful `Response`.*

## Entry points and setting ownership

`requests.request()` wraps `Session.request()` in a `with sessions.Session()` block, so its sockets and adapters are closed even when the call exits. Verb helpers mainly supply the method and parameters; `head()` is the notable default exception: it sets `allow_redirects=False` unless overridden. A persistent session's `get`, `post`, and related methods delegate to the same `request` method and inherit session state.

`Session.request` creates a `Request`, then calls `prepare_request`. Preparation merges request values over session values for dictionary settings (headers, parameters, authentication, and similar), while non-mapping settings use the request value when supplied. Session cookies are merged with request cookies, and—when `trust_env` is enabled—`.netrc` authentication and environment proxy/TLS settings may participate. Environment settings are merged with explicit and session settings immediately before `send`; `trust_env=False` prevents that environment contribution.

The resulting `PreparedRequest` is the transport boundary: it contains the normalized method and URL, case-insensitive headers, encoded body, cookie header, authentication changes, and response hooks. `PreparedRequest.prepare` deliberately prepares authentication after the body and headers, then installs hooks, allowing authenticators to operate on a complete request and add a hook safely. A `Request` is not sendable directly; `Session.send` rejects it and requires a `PreparedRequest`.

## Preparation and body invariants

Preparation normalizes the method to uppercase and validates/requotes the URL, including query parameters. It chooses body encoding as follows:

- `json` is used only when `data` is absent, producing UTF-8 JSON and `application/json`.
- Mapping or tuple data is form encoded; `files` creates multipart form data.
- An iterator or other streamed body is retained as the body. A known length produces `Content-Length`; otherwise the request uses `Transfer-Encoding: chunked`.
- Body-bearing methods without a body receive `Content-Length: 0`; `GET` and `HEAD` do not receive that implied length.
- File-like or iterator bodies record a starting position when possible. That position is required to rewind a consumed body if a redirect repeats it; an unrewindable body raises rather than silently sending an incomplete request.

Cookie preparation stores the jar on `_cookies` and generates the `Cookie` header. It cannot regenerate that header on a later call unless the existing `Cookie` header is removed; redirect processing therefore removes the old header before rebuilding cookies for the copied request.

## Send, hooks, cookies, and streaming

`Session.send` fills defaults for `stream`, TLS verification, client certificate, and proxies, selects the adapter by URL prefix, and records elapsed time around `adapter.send`. The adapter asks urllib3 for the response with `preload_content=False`; transport exceptions are mapped to Requests exceptions such as `ConnectionError`, `ConnectTimeout`, `ProxyError`, `SSLError`, `ReadTimeout`, or `InvalidHeader` at that boundary.

After the adapter returns, response hooks are dispatched before session cookie persistence and redirect resolution. The `response` hook may be one callable or a list; each callable receives the current response and keyword arguments, and a non-`None` return value becomes the input to the next hook. Thus hooks can replace the response, while `None` means “keep the current response.” An exception from a hook is not swallowed. Hook merging preserves session hooks unless the request explicitly supplies a non-empty replacement, avoiding the empty default hook list disabling session hooks.

The session extracts `Set-Cookie` data from the response into its cookie jar. It also extracts cookies from responses in a hook-created history and from each response in a redirect chain. With `stream=False` (the default), `send` accesses `r.content` before returning, joining `iter_content` chunks and consuming the raw stream. With `stream=True`, content remains lazy: `iter_content` reads from the raw urllib3 stream and translates protocol, decoding, read-timeout, and SSL failures into Requests exceptions. A caller should consume or close a streamed response; `Response.close()` closes the raw object and releases the connection.

## Redirect control flow

Redirect following is enabled by `Session.request` by default except for `HEAD`'s helper default, and is implemented in `SessionRedirectMixin.resolve_redirects` as a generator. A response is redirectable only when its status is one of 301, 302, 303, 307, or 308 and it has a `Location` header. Before following a redirect, Requests records history, consumes the prior response (falling back to a raw read for selected decoding failures), enforces `max_redirects` (30 by default), and closes the prior response to release its connection.

For each next request it copies the prior `PreparedRequest`, resolves scheme-relative and relative locations, preserves a prior fragment when the new location has none, and applies redirect method rules. 303 and 302 change non-`HEAD` methods to `GET`; a 301 changes `POST` to `GET`; 307 and 308 preserve the method and body. For the method-changing cases, content headers and the body are removed. For a preserved body, a recorded file position is rewound, and failure raises `UnrewindableBodyError` rather than risking a malformed retry.

Redirect processing rebuilds proxies for the new URL and removes/recreates proxy authorization as appropriate. It strips `Authorization` when host, port, or scheme changes, with the same-host standard-port `http` to `https` transition allowed; trusted environment `.netrc` credentials can then be applied for the new URL. Response cookies are extracted into the copied request and merged with the session jar before the new `Cookie` header is prepared.

The redirected request is sent with `allow_redirects=False`, so the generator owns the chain and can yield each intermediate response. `Session.send` collects those responses, inserts the initial response at the front, returns the final response, and assigns `Response.history` oldest-first. If redirects are disabled, the response still gets a lazily prepared `Response.next` request when one exists. A chain over the limit raises `TooManyRedirects` with the current response; it is not returned as a normal final response.

## Final response and failure semantics

The final `Response` retains its originating `PreparedRequest`, URL, status, headers, elapsed time, cookies, raw stream, and redirect history. Accessing `content`, `text`, or `json()` can trigger decoding or parsing errors; HTTP status errors are raised only when the caller invokes `raise_for_status()` (or indirectly through `ok`), not merely because the status is 4xx or 5xx. Transport, body-rewind, hook, redirect-limit, and response-consumption failures remain exceptions, preserving the distinction between an HTTP response and failure to complete the lifecycle.

## Focused behavioral evidence

The lifecycle is exercised rather than inferred from object names:

- Hook tests verify callable and list dispatch, replacement values, and `None` preservation ([`tests/test_hooks.py`](../../tests/test_hooks.py)).
- Redirect tests verify 301/302/303 method changes, 307 body preservation, redirect history, fragment preservation, header/body removal, and the configurable redirect limit ([`tests/test_requests.py`](../../tests/test_requests.py)).
- Low-level tests verify authentication is removed and reapplied across a redirect, failed chunked responses raise, streamed uploads use chunked encoding when necessary, and history records intermediate responses ([`tests/test_lowlevel.py`](../../tests/test_lowlevel.py)).
- Streaming tests verify partial-body redirect continuation, lazy iteration, context-manager closure, and explicit closing of an unconsumed response ([`tests/test_requests.py`](../../tests/test_requests.py)).

These behaviors are important change constraints: alterations to preparation order, hook timing, cookie extraction, redirect copying, or stream consumption can change both what reaches the server and when resources are released.

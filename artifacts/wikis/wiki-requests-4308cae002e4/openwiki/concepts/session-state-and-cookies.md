---
type: state-management concept
title: Session State, Settings, Hooks, and Cookies
description: How Requests separates persistent Session configuration from per-request inputs, merges their settings, and carries cookies and hooks through preparation, sending, and redirects. Includes lifecycle cleanup and the prepared-request path that bypasses Session state unless explicitly used.
tags: [sessions, cookies, hooks, prepared-requests, request-lifecycle]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-e4bdfb6e0ab0d62c0db6c05f
    resource: repo://docs/user/advanced.rst
  - id: openwiki-source-bd99a2e7f922544c72b96ecf
    resource: repo://src/requests/cookies.py
  - id: openwiki-source-b8c44f948ed4481d1a909d2b
    resource: repo://src/requests/hooks.py
  - id: openwiki-source-5f245c6155f7a25871e9633a
    resource: repo://src/requests/models.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
  - id: openwiki-source-4bbf752e83b8c72d15784086
    resource: repo://tests/test_hooks.py
  - id: openwiki-source-df7e6372695c1f87d35d072b
    resource: repo://tests/test_requests.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Session State, Settings, Hooks, and Cookies

A `requests.Session` is the stateful boundary around otherwise independent HTTP
calls. It owns defaults such as headers, authentication, query parameters,
proxies, TLS verification and client certificates; it also owns the cookie jar,
response hooks, adapters, redirect limit, and environment policy. A `Request`
contains only the values for one call. Session state is reused, while values
passed to an individual call are used to prepare that call and do not become
new Session defaults.

This distinction also provides connection reuse through the Session's adapters.
Use a Session when cookies, defaults, hooks, or pooled connections should span
calls; use the top-level API or a standalone `Request` when that state should
not span calls. The documented Session contract and examples are in
[`advanced.rst`](../../docs/user/advanced.rst#session-objects), while the
implementation is in `src/requests/sessions.py`.

## Persistent and per-request state

The principal persistent fields initialized by `Session` are `headers`, `auth`,
`proxies`, `hooks`, `params`, `stream`, `verify`, `cert`, `cookies`,
`trust_env`, and `max_redirects`. `adapters` are also persistent and are the
connection-pooling and transport boundary. The defaults include TLS
verification (`verify=True`), environment use (`trust_env=True`), and an empty
`RequestsCookieJar`.

Per-call arguments are placed on a new `Request`, then `Session.request()` calls
`Session.prepare_request()` before it sends the resulting `PreparedRequest`.
The per-call `headers`, `params`, `auth`, and hooks are merged into the
corresponding Session values. A request's cookies are merged into a temporary
jar for that prepared request; sending `cookies={...}` therefore does not
mutate `Session.cookies`.

For dictionary-like settings, the general rule is **Session first, request
second**: request keys replace same-named Session keys. A request value of
`None` removes that key from the merged mapping. Non-mapping settings (for
example `verify`) are not merged structurally: an explicitly supplied request
value wins, otherwise the Session value is used. Environment-derived proxy and
certificate settings are incorporated later by `merge_environment_settings`
when the normal Session request path is used.

```mermaid
flowchart TD
    A["Session defaults"] --> M["merge_setting or merge_hooks"]
    B["Per-request values"] --> M
    M --> N["Request value wins on duplicate key"]
    N --> O["None-valued mapping keys are removed"]
    O --> P["PreparedRequest"]
    E["Environment settings"] --> Q["merge_environment_settings before send"]
    P --> Q
```

*This flow shows how persistent defaults, per-request overrides, and environment settings reach a send.*

### Hooks are a deliberate exception to naive dictionary merging

The only currently supported hook event is `response`. A hook may be one
callable or a list. `merge_hooks` treats an empty request or Session response
hook list as absent, preventing an empty default list from accidentally
suppressing a non-empty hook list; otherwise the hook mapping is merged using
the normal setting rules. In the common cases, a request with no hooks uses the
Session hooks, while a non-empty request hook list replaces the Session list.

After the adapter returns, `Session.send()` dispatches the `response` hooks with
the response and send keyword arguments. Each hook runs in order; if it returns
non-`None`, that returned object becomes the input to the next hook and the
final response. Hooks can therefore inspect or replace the response, and should
accept `**kwargs` when they need request/send context. The focused tests cover
callable versus list hooks, `None` returns, Session-only hooks, request override,
and hook arguments (`tests/test_hooks.py` and `tests/test_requests.py`).

## Cookie jars and the request/response boundary

`Session.cookies` is a `CookieJar`, by default a `RequestsCookieJar` that adds a
mapping-style interface for client convenience. Requests itself uses the
`CookieJar` interface, so externally supplied `http.cookiejar.CookieJar`,
`LWPCookieJar`, or `FileCookieJar` objects remain valid. Cookie selection is
still governed by `http.cookiejar` domain/path policy rather than by a simple
name-to-value dictionary; duplicate names can require domain and path arguments
when using the mapping helpers.

Preparation makes a new jar by copying Session cookies and then merging the
request cookies over it. `PreparedRequest.prepare_cookies()` asks
`get_cookie_header()` to apply the jar's policy for the request URL and writes
the resulting `Cookie` header. A prepared request retains the jar in
`PreparedRequest._cookies`. Because cookiejar header generation does not
regenerate an existing header, changing the jar after preparation requires
removing the `Cookie` header before calling `prepare_cookies()` again.

```mermaid
flowchart TD
    S["Session.cookies"] --> C["copy into temporary jar"]
    R["Request cookies"] --> C2["merge request cookies over Session"]
    C --> C2
    C2 --> H["CookieJar domain and path policy"]
    H --> P["PreparedRequest Cookie header"]
    X["Response Set-Cookie"] --> J["extract_cookies_to_jar"]
    J --> S
```

*This flow separates one-request cookie composition from persistence of server response cookies.*

There are two directions of cookie movement:

1. **Outbound composition:** Session cookies are combined with request cookies
   for the prepared request. A request cookie wins a same-name collision for
   that request, but the Session jar remains unchanged.
2. **Inbound persistence:** the adapter extracts response cookies into the
   response's `cookies`; `Session.send()` extracts cookies from the final
   response into `Session.cookies`. Redirect processing extracts intermediate
   response cookies into the next request's jar and also updates the Session
   jar after each redirected response. Consequently, a `Set-Cookie` on a
   redirect can be sent on the next hop and persists in the Session.

This is why a session cookie set by one call is available to later calls, while
an explicitly supplied per-request cookie is not automatically persisted. The
cookie tests also verify expiry removal, request-over-session precedence,
custom `CookieJar` support, and cookie propagation across redirects.

## Redirects and cookie handling

`Session.resolve_redirects()` copies the prior prepared request, normalizes the
new URL, adjusts the method and body for the redirect status, removes the old
`Cookie` header, and extracts cookies from the redirect response into the
copied request's jar. It then merges Session cookies and regenerates the header
before sending the next hop. This ordering matters: retaining the old header
would prevent the new jar contents from being reflected. The copied request's
jar may be a generic `CookieJar`, not necessarily a `RequestsCookieJar`.

The same redirect path also rebuilds proxies and authentication. Authorization
is removed when the redirect changes the host or otherwise crosses the
conditions handled by `should_strip_auth`; this prevents credentials from
leaking to an unrelated target. Redirects are bounded by `max_redirects`, with
`TooManyRedirects` raised when the limit is exceeded. See
[Redirects and authentication](../workflows/redirects-and-auth.md) for the
broader redirect policy and [Request and response model](request-response-model.md)
for the objects carried through the exchange.

## Lifecycle and cleanup

A Session is a context manager: `__enter__` returns the same Session and
`__exit__` calls `close()`. Closing closes every mounted adapter and therefore
its pooled connections. Prefer:

```python
with requests.Session() as session:
    response = session.get(url)
```

This guarantees adapter cleanup even when the block exits through an
unhandled exception. `close()` does not mean “clear cookies”; cookie state is a
separate Session field and should be cleared or replaced explicitly when that
is the intended lifecycle boundary.

## Prepared requests: the important caveat

`Request.prepare()` calls `PreparedRequest.prepare()` directly. It prepares
only the values present on the `Request`; it does **not** apply Session
headers, authentication, parameters, cookies, or hooks. This is useful when a
caller needs exact control over the bytes and headers, but it is a common way
to unintentionally lose Session state.

Use `Session.prepare_request(request)` instead when editing a prepared request
while retaining Session state. That method performs cookie conversion and
merging, setting merging, hook composition, and environment-based netrc auth
selection before returning the prepared object. Then call `session.send(prepped,
...)` after any deliberate edits.

There is a second boundary: preparation does not automatically apply
environment settings such as proxy variables or `REQUESTS_CA_BUNDLE`. For the
prepared-request flow, call `session.merge_environment_settings(prepped.url,
{}, None, None, None)` and pass the result to `send()` when environment behavior
is required. This is distinct from Session state merging and is documented in
[`Prepared Requests`](../../docs/user/advanced.rst#prepared-requests).

```mermaid
flowchart TD
    A["Request"] --> B["Request.prepare()"]
    B --> C["PreparedRequest with only Request values"]
    A --> D["Session.prepare_request()"]
    D --> E["PreparedRequest with Session state merged"]
    C --> F["session.send"]
    E --> F
    F --> G["hooks, response cookies, redirects"]
```

*The preparation choice determines whether Session state is applied; both paths can be sent, but only the Session path carries those defaults automatically.*

### Practical checklist

- Put reusable defaults and persistent cookies on a `Session`; pass one-off
  values on the request.
- Remember that request mappings override Session mappings, and `None` removes
  a merged mapping key.
- Use `Session.prepare_request()` rather than `Request.prepare()` when a
  manually edited prepared request must retain Session state.
- Regenerate the `Cookie` header after changing a prepared request's cookie jar.
- Treat response hooks as response transformation callbacks and preserve their
  `**kwargs` contract when consuming send context.
- Use a Session context manager to close adapters and release pooled resources.

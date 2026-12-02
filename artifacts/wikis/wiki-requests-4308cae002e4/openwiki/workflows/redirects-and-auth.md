---
type: security and request workflow
title: Redirect, Authentication, and Credential Safety Workflows
description: How Requests normalizes and follows redirects, changes methods and bodies, protects Authorization headers, persists cookies, and records redirect history. Also covers netrc, Basic and Digest authentication, replay limits, rewind requirements, and the tests that define edge-case behavior.
tags: [redirects, authentication, credentials, cookies, sessions, digest-auth, request-safety]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-5f4d49eb8b9d24de2c0a6254
    resource: repo://docs/user/authentication.rst
  - id: openwiki-source-a591abd337616158d4f5e05f
    resource: repo://src/requests/auth.py
  - id: openwiki-source-5f245c6155f7a25871e9633a
    resource: repo://src/requests/models.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
  - id: openwiki-source-d7ca7627329b313bdd367414
    resource: repo://src/requests/utils.py
  - id: openwiki-source-cd18d777380f9d4408625f1a
    resource: repo://tests/test_lowlevel.py
  - id: openwiki-source-df7e6372695c1f87d35d072b
    resource: repo://tests/test_requests.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Redirect, Authentication, and Credential Safety Workflows

Requests puts redirect handling in `SessionRedirectMixin`, while `Session` owns the
persistent state that makes a multi-request workflow useful: cookies, proxy and
TLS settings, authentication defaults, `trust_env`, and `max_redirects`. A prepared
request is copied for each hop; the copy is normalized and re-authenticated before
it is sent. This separation is important: a redirect is not a second call to the
high-level convenience API, but a controlled transformation of a
`PreparedRequest` followed by another adapter send.

See [request lifecycle](../architecture/request-lifecycle.md) for the surrounding
prepare/send pipeline and [session state and cookies](../concepts/session-state-and-cookies.md)
for the longer-lived state model. Proxy changes during the same workflow cross the
[urllib3, TLS, and proxy boundary](../integrations/urllib3-tls-and-proxies.md).

## Ordinary redirect control flow

`Session.request()` prepares the initial request, merges environment settings, and
calls `send()` with `allow_redirects` (default `True` for most methods; `HEAD`
defaults to `False`). The redirect generator starts from the response's `Location`
header. It decodes the header's HTTP representation, supports scheme-relative and
relative locations, requotes the resulting URI, and carries a fragment forward when
the new location has none.

```mermaid
sequenceDiagram
    participant App as Caller
    participant Ses as Session
    participant Mix as Redirect Logic
    participant Adp as Adapter
    participant Srv as Server
    App->>Ses: request and send prepared request
    Ses->>Adp: send request
    Adp->>Srv: HTTP request
    Srv-->>Adp: redirect response with Location
    Adp-->>Ses: Response
    Ses->>Mix: resolve_redirects
    Mix->>Mix: copy request and normalize URL
    Mix->>Mix: rebuild method, body, cookies, auth, proxy
    Mix->>Adp: send next request with redirects disabled
    Adp->>Srv: follow-up request
    Srv-->>Adp: next response
    Adp-->>Ses: Response and history
```

*This sequence shows one redirect iteration; the response becomes the next iteration's input.*

Before following a hop, Requests consumes the old response (or drains its raw body
when decoding fails) and closes it, releasing the connection to the pool. It appends
the response to an internal history list and exposes all redirect responses except
the original in `Response.history`, oldest first. This also explains why a streamed
redirect can still proceed after the caller has only partially read a response: the
redirect machinery finishes the release work itself.

The copied request is then changed as follows:

- A `303` or `302` changes every method except `HEAD` to `GET`; a `301` changes
  `POST` to `GET`. `307` and `308` retain method and body semantics.
- For statuses other than `307` and `308`, `Content-Length`, `Content-Type`, and
  `Transfer-Encoding` are removed and the body is set to `None`. This prevents a
  redirected `GET` from carrying the original upload. A retained body must be
  replayable: if it has a body position and a length/transfer header, Requests
  rewinds it before sending. A failed `tell()` is deliberately represented by a
  non-`None` sentinel so `rewind_body()` raises `UnrewindableBodyError` rather than
  silently hanging or sending an uncertain replay.
- The old `Cookie` header is removed. Cookies from the redirect response are
  extracted into the copied request, merged with the session cookie jar, and
  prepared for the new URL; the follow-up response is then merged back into the
  session jar.
- Proxy settings are re-evaluated for the new URL, including `NO_PROXY` behavior.
  Any old `Proxy-Authorization` is removed and regenerated only where appropriate;
  Requests avoids putting proxy credentials on TLS-tunneled requests.

A custom session can override `get_redirect_target()` when an application needs a
different interpretation of a malformed or nonstandard `Location` header. The
standard implementation is called repeatedly for the original and subsequent
responses, so an override should be deterministic or cache its result carefully.

### Redirect limits and failure boundaries

`Session.max_redirects` defaults to `30` (`DEFAULT_REDIRECT_LIMIT`). The generator
checks the accumulated history before each follow-up and raises
`TooManyRedirects` with the current response once the limit is reached. Setting
`session.max_redirects` changes this policy; setting `allow_redirects=False` leaves
the redirect response to the caller instead of entering the generator. Redirect
history is therefore both an observable audit trail and part of the limit/error
contract.

## Authorization is a host and scheme boundary

The security-sensitive operation is `rebuild_auth()`. It compares the previous and
new URLs before the next send. `Authorization` is stripped when the hostname
changes, when a port changes in a way that changes the URI authority, or on an
HTTP downgrade. The compatibility exception permits HTTP to HTTPS on the standard
ports (`80`/implicit to `443`/implicit), and equivalent default-port spellings do
not count as a boundary. This is intentionally narrower than “same origin” in
some details, but the invariant is clear: credentials do not follow an untrusted
host or downgrade.

After stripping, Requests may apply credentials for the destination from netrc when
`trust_env` is true. The initial preparation uses the same rule only when neither a
per-request nor session auth object is present. `get_netrc_auth()` checks `NETRC`,
then `~/.netrc` and `~/_netrc`, looks up the URL hostname, and returns a Basic-auth
login/password pair. Missing files return no credentials; parse, permission, or
I/O failures are ignored unless `raise_errors=True`. A netrc match is prepared as
HTTP Basic Auth and can override a raw `Authorization` header during preparation.
Set `session.trust_env = False` to disable netrc and environment-derived behavior.

Basic auth is deliberately simple: `HTTPBasicAuth` puts `Basic` plus the base64 of
`username:password` into `Authorization`. Custom schemes can subclass `AuthBase`
and modify a prepared request in `__call__`; handlers may also register response
hooks, which is how Digest authentication adds its challenge retry and redirect
reset behavior.

## Digest challenge and replay

`HTTPDigestAuth` keeps nonce, nonce count, challenge, body position, and 401-count
state in thread-local storage. On initial preparation it installs `handle_401` and
`handle_redirect` response hooks. A saved nonce allows the next request to carry a
Digest header immediately; otherwise the server's `401` challenge supplies the
realm, nonce, qop, algorithm, and optional opaque value.

```mermaid
sequenceDiagram
    participant Cli as Client
    participant Auth as Digest Auth
    participant Srv as Server
    Cli->>Srv: request without saved digest nonce
    Srv-->>Auth: 401 WWW-Authenticate Digest
    Auth->>Auth: parse challenge and build response digest
    Auth->>Auth: rewind body to saved position if needed
    Auth->>Srv: replay copied request with Authorization
    Srv-->>Cli: authenticated response
    alt another 401 on same challenge cycle
        Auth-->>Cli: return 401 without another replay
    end
    alt redirect response
        Auth->>Auth: reset 401 counter for new redirect target
    end
```

*This sequence shows the bounded 401 replay and why a redirect starts a fresh challenge allowance.*

The digest calculation supports MD5, MD5-sess, SHA, SHA-256, and SHA-512, and
supports `qop=auth` (or no qop); unsupported algorithms or `auth-int` produce no
usable digest header. The request-target uses the URL path, defaulting to `/`,
plus its query. A nonce change resets the nonce count; a repeated nonce increments
it and generates a new cnonce.

A digest response is retried at most once for a given 401 cycle: `num_401_calls`
is incremented before the retry and a subsequent 401 is returned rather than
looped. Before retrying, the response body is consumed and closed, cookies are
copied, and the original prepared request is cloned. If the original body was a
seekable file-like object, the saved position is restored; non-rewindable uploads
cannot be safely replayed. A redirect response resets the counter to permit a
challenge at the redirected endpoint, but the ordinary redirect auth boundary
still controls whether an old `Authorization` header survives.

## Tests that define the contract

The focused regression coverage is useful when changing this code:

- `tests/test_requests.py` verifies 301/302/303 method conversion, 307 POST/body
  preservation (including a seekable `BytesIO`), body/header purging, fragment
  preservation, cookie delivery across redirects, `Response.history`, default and
  custom redirect limits, and the host/scheme/port authorization rules.
- `tests/test_lowlevel.py::test_digestauth_401_count_reset_on_redirect` exercises
  the security boundary end to end: the first digest retry is authorized, the
  redirected request does not leak `Authorization`, and a new 401 challenge can
  authorize the final request. Nearby low-level tests ensure a repeated challenge
  is not retried indefinitely.
- `tests/test_requests.py::test_manual_redirect_with_partial_body_read` captures
  the stream lifecycle: redirect processing must release a partially consumed
  response before following it. The same file tests `rewind_body` and the body
  position recorded during preparation.

When modifying redirect or authentication behavior, preserve these invariants:
consume and close prior responses, never cross the off-host Authorization boundary,
never replay a body without a reliable rewind position, keep challenge retries
bounded, and retain history/limit semantics so callers can diagnose the workflow.

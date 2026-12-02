---
type: testing guide
title: Behavioral Tests and Local HTTP Harness
description: Explains how Requests runs pytest and doctest coverage, separates mock-style checks from live HTTP behavior, and uses deterministic local servers and httpbin fixtures. Maps focused tests to request preparation, transport, redirects, authentication, streaming, proxies, cookies, TLS, and utility changes.
tags: [testing, pytest, http-harness, requests, compatibility]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-05ccef8d4cf1698187f20464
    resource: repo://pyproject.toml
  - id: openwiki-source-042e05bb663605d09adced3b
    resource: repo://requirements-dev.txt
  - id: openwiki-source-f0a6e7dc03522b2682f88655
    resource: repo://tests/conftest.py
  - id: openwiki-source-4bbf752e83b8c72d15784086
    resource: repo://tests/test_hooks.py
  - id: openwiki-source-cd18d777380f9d4408625f1a
    resource: repo://tests/test_lowlevel.py
  - id: openwiki-source-31f697949d3a8019821aba7f
    resource: repo://tests/test_packages.py
  - id: openwiki-source-df7e6372695c1f87d35d072b
    resource: repo://tests/test_requests.py
  - id: openwiki-source-b875cbc486bbc1228cf10551
    resource: repo://tests/test_structures.py
  - id: openwiki-source-fbbcceedac4f53ff9fa068ca
    resource: repo://tests/test_testserver.py
  - id: openwiki-source-bd37af7b4378e3d57fbec461
    resource: repo://tests/test_utils.py
  - id: openwiki-source-1894311a0a4c6439f662b990
    resource: repo://tests/testserver/server.py
  - id: openwiki-source-ccd2623ea7a88d6abc2d9b5a
    resource: repo://tox.ini
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Behavioral Tests and Local HTTP Harness

Requests’ test suite is organized around observable behavior rather than only unit coverage. Small tests exercise preparation, structures, hooks, and utilities directly; HTTP-facing tests verify the contract at the session/adapter boundary; and a deliberately small socket harness supplies protocol edge cases that an external service cannot reliably model. This makes the suite useful both for regression diagnosis and for planning a safe change alongside the [request lifecycle](../architecture/request-lifecycle.md) and [session transport](../architecture/session-transport.md) documentation.

## How the suite is invoked

`pyproject.toml` makes `tests` the pytest test path, enables `--doctest-modules`, and uses `NORMALIZE_WHITESPACE` plus `ELLIPSIS` doctest options. The development requirements install the package with SOCKS support, pytest, coverage tooling, `pytest-httpbin`, a pinned `httpbin`, `trustme`, and wheel. `tox.ini` runs the same pytest command across Python 3.9–3.14, with a default environment and a `use_chardet_on_py3` variant; both include the `security` and `socks` extras. A normal full run is therefore:

```console
python -m pytest
```

Targeted pytest paths or node expressions are preferable while changing one behavior. Keep the full tox matrix for compatibility-sensitive changes, dependency/SSL changes, or release confidence; the [contributing and release guide](../operations/contributing-and-release.md) is the place for project-wide release procedure.

## Two complementary HTTP boundaries

The `httpbin` and `httpbin_secure` fixtures are wrappers around the `pytest-httpbin` fixtures. `prepare_url` normalizes the base URL to one trailing slash and joins suffixes, avoiding accidental URL construction differences (including the trailing-slash regression called out in `tests/conftest.py`). These fixtures are integration-style: Requests performs a real HTTP exchange against a service that can echo request data, issue redirects, set cookies, delay, authenticate, gzip, or expose TLS behavior.

The suite does **not** make external httpbin the only authority. `tests/testserver/server.py` provides a deterministic in-process socket server for malformed responses, exact raw-request assertions, request counts, and controlled timing. It listens on an ephemeral port, signals readiness before yielding `(host, port)`, accepts a configured number of connections, records handler results, and closes its socket and thread on context exit. `text_response_server` and `basic_response_server` cover minimal valid responses; custom handlers can consume bytes and send exactly the wire response under test.

```mermaid
sequenceDiagram
    participant T as Test
    participant S as Local Server
    participant R as Requests
    participant U as urllib3
    T->>S: enter context; bind ephemeral port
    S-->>T: ready host and port
    T->>R: send request to local URL
    R->>U: adapter performs transport
    U->>S: raw HTTP bytes
    S-->>U: controlled response bytes
    U-->>R: response or transport error
    R-->>T: observable result
    T->>S: leave context; stop and join thread
```

*The local harness makes request bytes, response framing, timing, and server shutdown observable without relying on a remote service.*

`TLSServer` extends the same lifecycle with a server-side `SSLContext`, certificate chain and key, and optional client-certificate verification. Separately, `nosan_server` in `conftest.py` creates a `trustme` CA and a localhost certificate with no `subjectAltName`, wraps Python’s `HTTPServer`, and returns `(host, port, ca_bundle)` so warning behavior can be tested with a controlled trust bundle. The `test_testserver.py` tests are important harness invariants: response correctness, multiple-request limits, timeout behavior, handler-result capture, and guaranteed thread termination on exceptions or no connections. One recovery test is explicitly skipped under xdist because it is nondeterministic there.

## What the focused tests protect

### Preparation and wire protocol

Use `tests/test_adapters.py` for adapter URL formatting, especially leading path separators. Use the early portions of `tests/test_requests.py` for URL normalization, parameter ordering and encoding, method-dependent `Content-Length`, binary bodies, headers, hooks, and prepared requests. Use `tests/test_lowlevel.py` when a change affects bytes on the wire: generator uploads must use chunked transfer encoding, `Host` must appear exactly once, conflicting response `Content-Length` headers raise `InvalidHeader`, fragments are not sent, and malformed chunked responses become `ChunkedEncodingError`.

`test_lowlevel.py` is also the narrowest place for protocol-sensitive redirect cases that need byte-level assertions: non-ASCII `Location` normalization, fragment propagation, and alternate JSON encodings. These local tests complement, rather than duplicate, the broader httpbin checks.

### Redirects, authentication, and cookies

For redirect policy or request mutation, start with the redirect block in `tests/test_requests.py` (roughly `test_HTTP_302_ALLOW_REDIRECT_GET` through cookie/redirect tests). It covers method changes for 301/302/303 while preserving `HEAD`, 307 body preservation, maximum redirects, removal of body-related headers, history, fragments, and cookie propagation/expiry. The later `SessionRedirectMixin` tests use a fake session and synthetic responses to isolate redirect state transitions without a network server; use them when changing redirect mechanics rather than endpoint behavior.

Authentication has two useful boundaries. The httpbin tests cover successful and failed Basic/Digest exchanges, Digest algorithms, cookies returned by authentication, streaming, and netrc behavior. The local low-level Digest tests assert the harder invariants: a 401 challenge is answered only once, credentials are not sent on an unrelated redirect, a successful exchange resets the 401 counter, and `WWW-Authenticate` on a 200 does not trigger authentication. Changes to auth parsing or redirect credential stripping should run both the relevant `test_requests.py` auth tests and these `test_lowlevel.py` tests.

Cookie changes belong first in the cookie cluster in `tests/test_requests.py` and in the cookie-jar/structure portions of that file: session persistence, request-only cookies, request-over-session precedence, expiry, redirect merging, generic `CookieJar` compatibility, duplicate names, and case behavior. `tests/test_structures.py` is the focused check for `CaseInsensitiveDict` and `LookupDict`, including case-insensitive lookup/deletion, preserved display casing, copying, equality, and missing-key semantics.

### Streaming, transport, proxies, and TLS

For streaming or response lifecycle changes, run the response/stream tests around `test_iter_content_wraps_exceptions`, response iteration, `iter_lines`, context-manager closure, unconsumed session responses, and the low-level chunked tests. The `Server` context manager’s `wait_to_close_event` is useful when a test must keep a connection open until the client has consumed or asserted on it.

For proxy changes, run the proxy cluster in `tests/test_requests.py` plus `test_use_proxy_from_environment` in `tests/test_lowlevel.py`. The latter parametrizes lowercase and uppercase `http_proxy`, `https_proxy`, and `all_proxy` environment variables and uses a fake SOCKS endpoint whose lack of a response must surface as `ConnectionError`; the former checks environment precedence, proxy authorization, redirects, prepared requests, and invalid proxy URLs. Do not infer proxy correctness from a successful httpbin request alone.

For TLS or certificate changes, run the `httpbin_secure` tests, `test_https_warnings` with `nosan_server`, and the `TLSServer`-backed mutual-TLS tests near the end of `test_requests.py`. They cover CA bundles, invalid certificate paths, warning compatibility, verification failures, separate connection pools for TLS settings, and client certificates. The local certificate fixtures keep failures attributable to Requests rather than a public CA or network.

### Utilities and compatibility

`tests/test_utils.py` is the focused suite for pure or environment-mediated helpers: `super_len` across strings, streams, files, tar members, partial reads, and broken `tell`; netrc parsing and hostile URL handling; key/value normalization; header quoting; environment proxy and `no_proxy` CIDR behavior; URL quoting/parsing; cookie helpers; and archive/path utilities. These tests often need no server and are the fastest feedback for utility changes. `tests/test_structures.py`, `tests/test_hooks.py`, `tests/test_packages.py`, and `tests/test_help.py` similarly isolate public compatibility surfaces and optional dependency behavior.

## A practical change-to-test map

| Change area | First narrow run | Add when the change crosses a boundary |
| --- | --- | --- |
| URL/request preparation or adapter formatting | `python -m pytest tests/test_adapters.py tests/test_requests.py -k 'prepar or URL or content_length or header'` | `tests/test_lowlevel.py` for raw bytes |
| Transport, connection reuse, streaming, or response closure | `python -m pytest tests/test_lowlevel.py tests/test_requests.py -k 'stream or chunked or response or connection'` | `tests/test_testserver.py` for lifecycle changes |
| Redirects and history | `python -m pytest tests/test_lowlevel.py tests/test_requests.py -k 'redirect or history or fragment'` | auth and cookie clusters when credentials/cookies cross redirects |
| Basic/Digest auth or credential stripping | `python -m pytest tests/test_lowlevel.py tests/test_requests.py -k 'digest or auth or netrc'` | secure/httpbin tests for end-to-end auth |
| Proxies and environment selection | `python -m pytest tests/test_lowlevel.py -k proxy tests/test_requests.py -k proxy` | SOCKS tox environment for optional dependency coverage |
| Cookies and header mappings | `python -m pytest tests/test_structures.py tests/test_requests.py -k 'cookie or CaseInsensitive or header'` | redirect tests for merge/persistence behavior |
| TLS, verification, warnings, or mTLS | `python -m pytest tests/test_requests.py -k 'ssl or TLS or certificate or https or pool'` | `trustme`/security tox variants |
| Utility functions | `python -m pytest tests/test_utils.py` | request tests if the helper changes preparation or environment behavior |

The auth expression above is intentionally illustrative: quote and refine `-k` expressions for the shell in use; a safer exact invocation is to name individual nodes from `pytest --collect-only`. Finally, run `python -m pytest` before merging a cross-cutting change, because doctests, optional extras, fixture interactions, and compatibility tests are part of the supported behavior—not merely external-service smoke tests.

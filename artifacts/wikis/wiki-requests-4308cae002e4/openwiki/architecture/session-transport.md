---
type: architecture concept
title: Sessions, Adapters, and Connection Transport
description: Explains how a Requests Session owns defaults and selects transport adapters, and how HTTPAdapter turns a PreparedRequest into a pooled urllib3 exchange. Covers TLS and proxy selection, retries, response construction, extension hooks, and cleanup.
tags: [sessions, transport, adapters, urllib3, tls, proxies]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-837988865e770021aeec46db
    resource: repo://src/requests/adapters.py
  - id: openwiki-source-f27ec0f01b1f76e2dbb5591e
    resource: repo://src/requests/certs.py
  - id: openwiki-source-b7a19d90a95969e82d5c3ee6
    resource: repo://src/requests/compat.py
  - id: openwiki-source-5f245c6155f7a25871e9633a
    resource: repo://src/requests/models.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
  - id: openwiki-source-c1d40532e76797de09fd0fb6
    resource: repo://tests/test_adapters.py
  - id: openwiki-source-df7e6372695c1f87d35d072b
    resource: repo://tests/test_requests.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Sessions, Adapters, and Connection Transport

A `Session` is the stateful boundary around an HTTP exchange. It owns reusable defaults—headers, cookies, authentication, proxies, hooks, streaming, TLS verification, client certificates, redirect limits, and environment trust—and creates one `HTTPAdapter` for `https://` and one for `http://` by default. The adapter is the transport boundary: `BaseAdapter` defines `send` and `close`, while `HTTPAdapter` implements those operations on top of urllib3.

This page focuses on transport after a request has been prepared. Preparation and the broader request lifecycle are described in [Request lifecycle](request-lifecycle.md); TLS and proxy deployment considerations are in [urllib3 TLS and proxies](../integrations/urllib3-tls-and-proxies.md).

## End-to-end control flow

```mermaid
sequenceDiagram
    participant Caller
    participant Session
    participant Adapter
    participant Pool as urllib3 pool or proxy manager
    participant Server
    Caller->>Session: request(method, URL, options)
    Session->>Session: merge session, request, and environment settings
    Session->>Session: prepare Request into PreparedRequest
    Session->>Session: get_adapter(URL)
    Session->>Adapter: send(PreparedRequest, TLS, proxy, stream, timeout)
    Adapter->>Adapter: select pool, configure TLS, choose request URL
    Adapter->>Pool: urlopen(method, URL, body, headers, retries, timeout)
    Pool->>Server: HTTP or HTTPS exchange
    Server-->>Pool: urllib3 response
    Pool-->>Adapter: response with unconsumed body
    Adapter->>Adapter: build_response()
    Adapter-->>Session: Response with raw urllib3 body
    Session->>Session: hooks, cookies, redirects, optional content read
    Session-->>Caller: Response
```

*The sequence shows ownership and the handoff from Session policy to adapter transport and urllib3 response handling.*

`Session.request()` builds a `Request`, calls `prepare_request()`, merges environment settings, and calls `send()`. `Session.send()` supplies session defaults for `stream`, `verify`, and `cert`, resolves proxies when none were passed, selects an adapter, records elapsed time, runs response hooks, persists cookies, optionally follows redirects, and consumes content when streaming is disabled. The adapter receives only a `PreparedRequest`; passing an unprepared `Request` to `Session.send()` is rejected.

## Session defaults and adapter selection

A new Session defaults to `verify=True`, `cert=None`, `stream=False`, `trust_env=True`, an empty proxy map, a cookie jar, and a 30-redirect limit. Request-level mappings are merged with session mappings; non-mapping values such as `verify` use the request value when explicitly supplied. With `trust_env`, environment proxies and `REQUESTS_CA_BUNDLE` or `CURL_CA_BUNDLE` can contribute before the final settings are passed to the adapter.

Adapters are selected by case-insensitive prefix matching. `mount(prefix, adapter)` registers an adapter and keeps the mapping ordered by descending prefix length, so a host- or path-specific mount wins over `https://` or `http://`. This is the principal extension boundary for routing a URL to a custom `BaseAdapter` or an `HTTPAdapter` subclass. If no prefix matches, Session raises `InvalidSchema`.

The built-in `HTTPAdapter` is not a singleton: each default mount has its own pool manager and lifecycle. Replacing or adding mounts therefore changes both routing and connection ownership. `Session.close()` calls `close()` on every currently mounted adapter; callers should use a Session as a context manager when its pooled resources should be released deterministically.

## HTTPAdapter pool and proxy ownership

`HTTPAdapter` initializes a urllib3 `PoolManager` with `pool_connections=10`, `pool_maxsize=10`, and `pool_block=False` by default. The pool manager caches connection pools; it is not recreated for every request. A proxy URL gets a cached manager in `proxy_manager`, keyed by the normalized proxy string. SOCKS URLs use `SOCKSProxyManager`; other proxies use urllib3's `ProxyManager` and receive proxy credentials through `proxy_headers()`.

`get_connection_with_tls_context()` selects the request's proxy, builds host and TLS pool-key parameters, validates the proxy URL, and obtains a connection from either the proxy manager or the main pool manager. `request_url()` sends only the path for direct connections and HTTPS tunnels, but sends the full URL for ordinary HTTP proxy requests; it also avoids confusing urllib3 with a path beginning in `//`. The older `get_connection()` hook remains for compatibility but is deprecated for custom adapters in favor of `get_connection_with_tls_context()`.

`HTTPAdapter.close()` clears the main pool and every cached proxy manager, closing pooled connections. Adapter pickling intentionally excludes live managers and reconstructs a fresh pool manager on unpickling. Subclasses can override `init_poolmanager()`, `proxy_manager_for()`, `cert_verify()`, `build_connection_pool_key_attributes()`, `add_headers()`, `request_url()`, and the connection-selection hooks; these are the supported seams for transport customization rather than changes to Session routing.

## TLS, proxies, and retries

TLS settings are part of connection-pool selection. For an HTTPS request, `verify=True` requires certificate verification using the default certifi bundle from `requests.certs.where()` (resolved through `DEFAULT_CA_BUNDLE_PATH`); a string is interpreted as either a CA file or directory. `verify=False` sets `CERT_NONE` and disables CA locations. A client certificate may be one file or a `(cert_file, key_file)` tuple. Missing CA, certificate, or key paths raise `OSError` before the exchange.

The adapter applies `cert_verify()` to the selected connection and passes TLS-related pool-key values to urllib3 so incompatible TLS configurations do not silently share a pool. Proxy selection is URL-sensitive and honors the Session's resolved proxy mapping. Proxy credentials are placed in `Proxy-Authorization` for non-tunneled HTTP requests; urllib3 handles proxy authorization for the standard adapter, avoiding leakage into TLS-tunneled requests.

The default `max_retries=0` is deliberately a no-retry policy (`Retry(0, read=False)`). `send()` passes the adapter's `Retry` object to urllib3, so retries are not performed merely because a connection failed unless the caller configures them. An integer creates urllib3's corresponding retry policy; callers needing status-based or otherwise granular behavior pass `urllib3.util.Retry`, commonly while mounting the configured adapter. Retry and transport failures are translated into Requests exceptions such as `ConnectionError`, `ConnectTimeout`, `ReadTimeout`, `ProxyError`, `SSLError`, and `RetryError`.

## Sending and Response construction

`HTTPAdapter.send()` performs a stable sequence:

1. Select a connection using URL, proxy, TLS verification, and client-certificate settings.
2. Verify the connection's TLS material and let the subclass add transport headers.
3. Choose the wire URL and infer chunked transfer when a body has no `Content-Length`.
4. Convert a scalar or `(connect, read)` timeout into urllib3's `Timeout` object.
5. Call `conn.urlopen()` with redirects disabled, unpreloaded content, disabled urllib3 decoding, the configured retry policy, and the request method, body, and headers.
6. Translate urllib3 and socket failures, then build and return a Requests `Response`.

`build_response()` preserves the urllib3 object as `Response.raw`, copies headers into a case-insensitive mapping, derives encoding from headers, records status, reason, URL, originating `PreparedRequest`, and adapter connection, and extracts response cookies. The body is intentionally unconsumed at this boundary: `Session.send()` reads `r.content` when `stream=False`; with streaming enabled, `Response.iter_content()` reads from the urllib3 raw stream. Closing a response releases its raw connection, while exhausting content also lets urllib3 release it.

Redirects are Session behavior rather than adapter behavior. When enabled, Session consumes and closes the prior response, rebuilds the URL, method, body, cookies, authentication, and proxy settings, then sends the next prepared request through the selected adapter. It strips authorization when a redirect changes the security boundary and raises `TooManyRedirects` after the configured limit.

## Tests that define the contract

The focused tests assert that mounted adapters are ordered by longest prefix, matching is case-insensitive, and the most-specific host/path prefix wins (`tests/test_requests.py`, `test_transport_adapter_ordering` and `test_session_get_adapter_prefix_matching*`). They also exercise custom retry policies with a status-forcelist and verify pool failure behavior when a pool is closed (`tests/test_requests.py`, `test_urllib3_retries` and `test_urllib3_pool_connection_closed`). `tests/test_adapters.py` protects URL normalization for a path beginning with repeated slashes. These tests are useful starting points when changing mount ordering, retry defaults, proxy URL formation, or pool lifecycle.

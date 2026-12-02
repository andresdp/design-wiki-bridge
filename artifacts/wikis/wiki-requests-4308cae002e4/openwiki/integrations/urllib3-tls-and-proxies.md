---
type: integration concept
title: urllib3, TLS, Proxy, and Environment Integrations
description: Explains how Requests selects environment or explicit proxies and turns TLS, proxy, retry, and certificate settings into urllib3 pools. Covers CA bundles, client certificates, proxy credentials, SOCKS support, dependency boundaries, and operational security.
tags: [urllib3, TLS, proxies, environment, certificates, transport]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-e4bdfb6e0ab0d62c0db6c05f
    resource: repo://docs/user/advanced.rst
  - id: openwiki-source-9fe3a610596da7b7f2c71115
    resource: repo://setup.py
  - id: openwiki-source-837988865e770021aeec46db
    resource: repo://src/requests/adapters.py
  - id: openwiki-source-f27ec0f01b1f76e2dbb5591e
    resource: repo://src/requests/certs.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
  - id: openwiki-source-d7ca7627329b313bdd367414
    resource: repo://src/requests/utils.py
  - id: openwiki-source-df7e6372695c1f87d35d072b
    resource: repo://tests/test_requests.py
  - id: openwiki-source-bd37af7b4378e3d57fbec461
    resource: repo://tests/test_utils.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# urllib3, TLS, Proxy, and Environment Integrations

Requests' default transport is `HTTPAdapter`, a bridge between the Session transport contract and urllib3. The adapter owns one urllib3 `PoolManager` for direct connections and lazily caches a `ProxyManager` per proxy URL. Sessions normally mount an adapter for both `http://` and `https://`; the adapter is therefore the boundary where request settings become connection-pool state and urllib3 exceptions become Requests exceptions. See [Session and transport architecture](../architecture/session-transport.md) for the surrounding lifecycle.

## Selection and connection flow

A normal `Session.request()` prepares the request, gathers environment settings, merges them with session and method settings, and calls `Session.send()`. Explicit proxy entries win over environment entries because environment values are inserted with `setdefault`; session-level values are merged afterward according to the normal Requests setting precedence. Set `Session.trust_env = False` to disable environment-derived proxies, CA-bundle variables, and netrc-based environment behavior.

```mermaid
flowchart TD
    A["PreparedRequest URL"] --> B["Session.merge_environment_settings"]
    E["HTTP_PROXY HTTPS_PROXY ALL_PROXY"] --> B
    N["NO_PROXY or explicit no_proxy"] --> B
    C["Explicit proxies mapping"] --> B
    B --> D{"Proxy selected?"}
    D -->|"no"| P["urllib3 PoolManager"]
    D -->|"yes"| Q{"Proxy scheme"}
    Q -->|"http or https"| R["urllib3 ProxyManager"]
    Q -->|"socks"| S["urllib3 SOCKSProxyManager"]
    P --> T["TLS pool key and certificate settings"]
    R --> T
    S --> T
    T --> U["urllib3 connection and request"]
    V["REQUESTS_CA_BUNDLE or CURL_CA_BUNDLE"] --> B
```

*Environment and explicit proxy selection converge on a direct pool or a proxy manager, after which TLS and certificate settings identify the urllib3 connection pool.*

`resolve_proxies()` and `get_environ_proxies()` honor `no_proxy`/`NO_PROXY`, including host, host-with-port, domain-suffix, and supported IP/network bypass checks. `select_proxy()` then applies the most specific available key in this order: `scheme://hostname`, `scheme`, `all://hostname`, and `all`. A proxy URL without a scheme is normalized to `http`; a malformed URL without a host raises `InvalidProxyURL`. For an HTTP request through a non-SOCKS proxy, the adapter sends the absolute URL; for direct, HTTPS-tunneled, or SOCKS traffic it uses the path form appropriate to urllib3.

Environment variables are not implicitly applied merely by preparing a request. Code that calls `Session.send()` on a prepared request must explicitly call `merge_environment_settings(prepped.url, {}, None, None, None)` and pass the returned settings if it wants environment proxies or CA bundles. This is especially important for `REQUESTS_CA_BUNDLE` in custom prepared-request workflows.

## urllib3 pools, retries, and adapter extension points

`HTTPAdapter` initializes `PoolManager(num_pools=pool_connections, maxsize=pool_maxsize, block=pool_block)`. Its defaults are 10 cached pools, 10 connections per pool, and non-blocking pool exhaustion. `max_retries=0` becomes `Retry(0, read=False)`; a numeric value becomes urllib3's `Retry.from_int`, while callers can pass a configured urllib3 `Retry` for granular policy. The adapter passes that retry policy to `conn.urlopen()` and deliberately does not retry a request after data has reached the server by default.

Proxy managers reuse the adapter's pool sizing and are cached by the exact normalized proxy URL. HTTP-family proxies are built with urllib3's `proxy_from_url`; SOCKS URLs use `SOCKSProxyManager`. `HTTPAdapter.proxy_manager_for()`, `init_poolmanager()`, `cert_verify()`, and `add_headers()` are deliberate subclassing hooks. `close()` clears the direct pool and every cached proxy pool, so closing a Session releases pooled connections. Pickling preserves pool configuration but recreates pools and proxy-manager state because the live pool manager is not pickleable.

The adapter maps urllib3 failures into Requests exceptions: proxy failures become `ProxyError`, TLS failures become `SSLError`, connection failures become `ConnectionError` or `ConnectTimeout`, read failures become `ReadTimeout`, and retry exhaustion caused by response status becomes `RetryError`. Invalid proxy URLs and missing certificate files fail before the request is sent.

## TLS verification and pool identity

HTTPS verification is enabled by default. The adapter's TLS pool-key construction distinguishes the request host, scheme, and port from SSL parameters:

- `verify=True` uses Requests' default SSL context and the `certifi` bundle exposed by `requests.certs.where()`.
- `verify=False` selects `CERT_NONE` and removes CA certificate settings. It accepts any presented certificate, including hostname mismatches and expired certificates, and is therefore vulnerable to man-in-the-middle attacks. Use it only for controlled local development or tests; prefer a correctly managed trust bundle in production.
- A string `verify` value is treated as a CA bundle file when it is not a directory, or as a CA directory when it is a directory. CA directories must be prepared for OpenSSL lookup (for example with `c_rehash`). A nonexistent or invalid bundle path raises `OSError` with a CA-bundle error.
- `REQUESTS_CA_BUNDLE` is preferred over `CURL_CA_BUNDLE` when `verify` is unset or `True`; an explicitly supplied `verify` path or `False` is not overwritten by these variables.

`cert_verify()` applies the final verification settings to the selected urllib3 connection. It also validates client-certificate paths. `cert` may be one PEM path containing certificate and key, or a `(certificate_path, key_path)` tuple; the key must currently be unencrypted. Missing certificate or key files raise `OSError` before urllib3 sends the request. Client certificates authenticate the client and do not replace server certificate verification.

Because the TLS parameters participate in urllib3 pool selection, changing `verify`, a CA path, or `cert` causes urllib3 to select a connection pool with compatible TLS attributes rather than silently reusing an incompatible one. Adapter subclasses that customize SSL contexts should override `build_connection_pool_key_attributes()` consistently: the documented SSL keys must agree with the desired context and certificate behavior.

## Proxy credentials and SOCKS

Credentials embedded in an HTTP proxy URL are extracted and converted to a `Proxy-Authorization` header by `proxy_headers()`. urllib3 receives that header as proxy metadata so it is sent to the proxy rather than accidentally tunneled to the origin during CONNECT. SOCKS proxy credentials are passed as `username` and `password` to `SOCKSProxyManager`; SOCKS support is optional and a missing dependency raises `InvalidSchema("Missing dependencies for SOCKS support.")` when such a proxy is selected.

Requests' runtime dependencies include `urllib3>=1.21.1,<3`, `certifi>=2017.4.17`, `charset_normalizer>=2,<4`, and `idna>=2.5,<4`, with Python `>=3.9`. The `socks` extra supplies `PySocks>=1.5.6, !=1.5.7`; the `use_chardet_on_py3` extra supplies `chardet>=3.0.2,<6` as the alternate character-detection dependency. `urllib3` and `certifi` are external boundaries: Requests consumes their pool, retry, proxy, and trust-store APIs rather than implementing TLS or socket protocols itself. Character detection is likewise delegated to the first available `chardet` or `charset_normalizer`; it affects response decoding, not TLS trust. The optional PySocks boundary is only exercised for `socks`, `socks4`, `socks4a`, or `socks5` proxy schemes.

## Configuration checklist and tests that matter

- Prefer explicit, maintained CA material or the current `certifi` bundle; do not treat `verify=False` as a certificate configuration.
- For a corporate proxy, provide a scheme-qualified URL and credentials through controlled configuration. Consider `NO_PROXY` for internal endpoints and verify that its host/network patterns match the intended scope.
- When using prepared requests, merge environment settings before `send()`; otherwise proxy and `REQUESTS_CA_BUNDLE` behavior can differ from `Session.request()`.
- Close the Session (or use it as a context manager) to clear direct and proxy pools.
- The focused tests cover environment CA precedence and fallback (`tests/test_requests.py`), `NO_PROXY`/`no_proxy` host and network bypass behavior (`tests/test_utils.py`), proxy selection through environment variables including SOCKS schemes (`tests/test_lowlevel.py`), proxy authorization and pool cleanup (`tests/test_requests.py`), and invalid CA/client-certificate paths (`tests/test_requests.py`).

For security-oriented configuration guidance, see [Configuration and security operations](../operations/configuration-and-security.md). Redirects may recompute proxy and authentication settings as the destination changes; see [Redirects and authentication](../workflows/redirects-and-auth.md).

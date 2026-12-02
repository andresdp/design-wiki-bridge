---
type: operational reference
title: Configuration, Compatibility, and Security Operations
description: Supported runtime and dependency constraints, import-time compatibility behavior, environment-derived configuration, TLS and credential defaults, warnings, and exception handling for safe Requests operations.
tags: [configuration, security, compatibility, tls, proxies, authentication, operations]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-e4bdfb6e0ab0d62c0db6c05f
    resource: repo://docs/user/advanced.rst
  - id: openwiki-source-5f4d49eb8b9d24de2c0a6254
    resource: repo://docs/user/authentication.rst
  - id: openwiki-source-64b30f5f2fadfa564d3e2c53
    resource: repo://docs/user/quickstart.rst
  - id: openwiki-source-9fe3a610596da7b7f2c71115
    resource: repo://setup.py
  - id: openwiki-source-05c295086257edc1b8b34f78
    resource: repo://src/requests/__init__.py
  - id: openwiki-source-837988865e770021aeec46db
    resource: repo://src/requests/adapters.py
  - id: openwiki-source-f27ec0f01b1f76e2dbb5591e
    resource: repo://src/requests/certs.py
  - id: openwiki-source-b6f4d01c173da599e6eab8b8
    resource: repo://src/requests/exceptions.py
  - id: openwiki-source-5f245c6155f7a25871e9633a
    resource: repo://src/requests/models.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
  - id: openwiki-source-d7ca7627329b313bdd367414
    resource: repo://src/requests/utils.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Configuration, Compatibility, and Security Operations

Requests deliberately combines conservative transport defaults with opt-in integration points for a process environment. The important operational distinction is that a `Session` trusts that environment by default: proxy variables, CA-bundle variables, and netrc credentials can change a request even when the call site does not mention them.

## Compatibility and import-time behavior

The package metadata requires Python **3.9 or newer** (`python_requires=">=3.9"`), and `setup.py` rejects older interpreters before installation. The declared runtime ranges are `charset_normalizer>=2,<4`, `idna>=2.5,<4`, `urllib3>=1.21.1,<3`, and `certifi>=2017.4.17`. The optional `chardet` route is constrained to `>=3.0.2,<6` through the `use_chardet_on_py3` extra. The package advertises CPython and PyPy for Python 3.9 through 3.14, but the authoritative compatibility gate is the Python requirement and the import-time checks, not the classifier list.

At import, Requests checks the installed urllib3 version and whichever character detector is available. An incompatible version causes a `RequestsDependencyWarning`; it does not itself abort the import. If neither acceptable `chardet` nor `charset_normalizer` is present, Requests warns with the same warning family. On platforms without standard-library SNI support, it attempts to inject urllib3's PyOpenSSL fallback; missing fallback dependencies are tolerated, while an old parseable `cryptography` version produces a performance warning. urllib3 `DependencyWarning` instances are silenced by Requests, so dependency policy warnings from Requests itself are the ones operators should monitor.

```mermaid
flowchart TD
    A["install or import Requests"] --> B["installation enforces Python 3.9 or newer"]
    B --> C["import checks dependency versions"]
    C --> D["warn with RequestsDependencyWarning when unsupported"]
    C --> E["if SNI is unavailable, try PyOpenSSL fallback"]
    D --> F["install NullHandler and expose API"]
    E --> F
```

This diagram separates the installation-time Python gate from import-time compatibility and logging setup.

A `NullHandler` is attached to the package logger so importing or using Requests does not emit “No handler found” warnings in an application that has not configured logging. `FileModeWarning` is enabled with the default warning behavior; it reports text-mode file uploads whose binary length cannot safely be inferred. Other deprecations, such as utility deprecations, use Python's warning machinery and should be treated separately from transport failures.

## Environment trust and request settings

`Session.trust_env` defaults to `True`. During `Session.request`, environment settings are merged before dispatch:

1. Proxy variables are collected with `get_environ_proxies`, subject to `no_proxy`/`NO_PROXY` bypass rules.
2. If `verify` is still `True` or `None`, `REQUESTS_CA_BUNDLE` is preferred and `CURL_CA_BUNDLE` is the fallback.
3. Per-request values and session values are merged, with the explicit request setting taking precedence over session configuration.

Set `session.trust_env = False` when a deployment must not inherit ambient proxy, CA-bundle, or netrc configuration. This is an explicit opt-out, not a global setting: a caller can still pass proxies, certificates, or authentication directly. Proxy selection supports scheme and host-specific keys, and redirect processing re-evaluates proxy settings so a redirect can enter or leave a `NO_PROXY` range. Proxy credentials in a proxy URL are converted into `Proxy-Authorization`; for HTTPS tunneling the adapter avoids putting that header into the tunneled request.

```mermaid
sequenceDiagram
    participant App as Application
    participant Ses as Session
    participant Env as Process Environment
    participant Adp as HTTP Adapter
    App->>Ses: request(url, verify, proxies)
    Ses->>Env: read proxy and CA settings when trust_env is true
    Ses->>Ses: merge explicit, session, and environment settings
    Ses->>Adp: send PreparedRequest with verify and proxies
    Adp->>Adp: configure TLS verification and proxy connection
    Adp-->>App: Response or Requests exception
```

This sequence shows where ambient configuration enters the request lifecycle.

## TLS verification and CA bundles

TLS server verification is enabled by default (`verify=True`). `verify` may be a boolean or a path to a CA bundle or certificate directory. With verification enabled and no explicit path, the adapter uses `certifi.where()` through `requests.certs`; packaging or managed environments may replace that CA-bundle location. A directory must be prepared with OpenSSL's `c_rehash`. If the selected bundle does not exist, the adapter raises `OSError` rather than silently proceeding.

`verify=False` is an explicit security opt-out: the adapter sets `CERT_NONE`, accepts any server certificate, and ignores hostname and expiration mismatches. It is appropriate only for controlled local development or testing; it makes the application vulnerable to man-in-the-middle attacks. A client certificate can be supplied as one file or as a `(cert, key)` pair; missing certificate or key paths also raise `OSError`.

`REQUESTS_CA_BUNDLE` and then `CURL_CA_BUNDLE` are consulted only while environment trust is enabled and only when the effective verify value has not already been replaced by a non-default value. For reproducible production behavior, set `Session.verify` or pass an explicit `verify` path and make the bundle lifecycle part of deployment management.

## netrc and redirect credential boundaries

When no explicit request or session authentication is present and `trust_env` is true, `Session.prepare_request` looks up credentials for the request hostname. It searches the path in `NETRC`, otherwise `~/.netrc` and `~/_netrc`; malformed or unreadable files are ignored by default. A matching entry becomes HTTP Basic authentication and overrides an `Authorization` header supplied through `headers=`. Use `trust_env=False`, explicit `auth`, or a controlled `NETRC` path when ambient credentials are not acceptable.

Redirects are a credential boundary. Requests removes `Authorization` when the redirect changes host, scheme, or meaningful port, while preserving the compatible standard `http` to `https` upgrade and same-scheme default-port cases. It then may apply netrc credentials for the new URL when environment trust remains enabled. Proxy configuration is rebuilt on each redirect, old proxy authorization is removed, and credentials are regenerated only for the current proxy; this prevents proxy credentials from being carried accidentally across routing changes. The default redirect limit is 30, after which `TooManyRedirects` is raised.

## Exception taxonomy and operational handling

Catch the narrowest meaningful Requests exception rather than treating all failures as HTTP status errors. `HTTPError` represents an HTTP-level error; `ConnectionError` covers connection failures and has `ProxyError` and `SSLError` specializations. `Timeout` is the common base for `ConnectTimeout` and `ReadTimeout`; a connect timeout is documented as safe to retry, while a read timeout only means the server did not send data in time. URL and request-shape failures include `URLRequired`, `MissingSchema`, `InvalidSchema`, `InvalidURL`, `InvalidHeader`, and `InvalidProxyURL`. Response/body failures include `ChunkedEncodingError`, `ContentDecodingError`, `StreamConsumedError`, and `UnrewindableBodyError`; `TooManyRedirects` indicates redirect policy exhaustion. All inherit from `RequestException` (with additional standard-library bases where appropriate), whose instances retain the related `request` and, when available, `response`.

Warnings are not substitutes for exception handling: `RequestsDependencyWarning` signals an unsupported or missing dependency combination, `FileModeWarning` signals an unsafe file-mode inference, and `RequestsWarning` is their common Requests warning base. Import-time compatibility warnings should prompt dependency correction; suppressing them can conceal an unsupported deployment.

## Safe operational checklist

- Keep `verify=True` and use the certifi bundle or an explicitly managed CA bundle; never make `verify=False` a blanket session default.
- Audit `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY`, `REQUESTS_CA_BUNDLE`, `CURL_CA_BUNDLE`, and `NETRC` in service environments.
- Set `trust_env=False` for isolation from untrusted process configuration, then provide required proxy, CA, and authentication settings explicitly.
- Treat proxy URLs and netrc files as secrets; protect their permissions and avoid logging them.
- Expect credentials to be stripped on unsafe redirects; use explicit authentication and inspect redirect history when diagnosing cross-host flows.
- Pin and verify the dependency ranges declared by `setup.py`, and fail deployment checks on unexpected `RequestsDependencyWarning` output.

For the lower-level TLS and proxy boundary, see [urllib3 TLS and proxies](../integrations/urllib3-tls-and-proxies.md). Redirect behavior is also described in [redirects and auth](../workflows/redirects-and-auth.md), and release-policy context belongs in [contributing and release](contributing-and-release.md).

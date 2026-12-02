---
type: public object model
title: Request, PreparedRequest, and Response Model
description: Defines how Requests turns caller input into a normalized, wire-ready PreparedRequest and exposes the resulting Response. Covers URL and header normalization, body encoding, bytes and text access, JSON, streaming, redirects, and status failures.
tags: [requests, http, request-model, response-model, streaming]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-e4bdfb6e0ab0d62c0db6c05f
    resource: repo://docs/user/advanced.rst
  - id: openwiki-source-64b30f5f2fadfa564d3e2c53
    resource: repo://docs/user/quickstart.rst
  - id: openwiki-source-b6f4d01c173da599e6eab8b8
    resource: repo://src/requests/exceptions.py
  - id: openwiki-source-5f245c6155f7a25871e9633a
    resource: repo://src/requests/models.py
  - id: openwiki-source-88f3784147045cf3be2bcbd0
    resource: repo://src/requests/sessions.py
  - id: openwiki-source-8f911a0623f33372d9585df9
    resource: repo://src/requests/structures.py
  - id: openwiki-source-df7e6372695c1f87d35d072b
    resource: repo://tests/test_requests.py
  - id: openwiki-source-b875cbc486bbc1228cf10551
    resource: repo://tests/test_structures.py
generated: { by: "openwiki/0.9.0", at: "2026-11-17T14:27:38.275Z" }
---

# Request, PreparedRequest, and Response Model

Requests separates **what the caller wants to send** from **the exact request sent on the wire** and **the server result**:

- `Request` is the caller-facing, mostly declarative input.
- `PreparedRequest` is the normalized and mutable wire representation. It contains the method, final URL, headers, and body that an adapter will send.
- `Response` represents the server result and points back to the `PreparedRequest` through `response.request`.

The high-level `requests.get()`, `post()`, and `Session.request()` APIs hide these transitions, but the same model applies. The `Session` path additionally merges session cookies, headers, authentication, hooks, and (when enabled) environment-derived authentication before preparation ([request lifecycle](../architecture/request-lifecycle.md)).

## Lifecycle at a glance

```mermaid
sequenceDiagram
    participant Caller
    participant Request
    participant Prep as PreparedRequest
    participant Session
    participant Server
    participant Response
    Caller->>Request: Supply method URL headers data files json
    Request->>Prep: prepare
    Note over Prep: Normalize URL and headers
    Note over Prep: Encode body and cookies
    Caller->>Session: send or use high level API
    Session->>Prep: Merge session state when applicable
    Session->>Server: Send exact prepared method URL headers body
    Server-->>Response: Status headers raw stream
    Response-->>Caller: bytes text JSON iterators status checks
    Response-->>Prep: request points to sent preparation
```

This diagram shows the object boundary; the response representations are alternative views over the same response body, not independent server payloads.

## Preparing a request

### `Request`: input, not the wire format

A `Request` accepts `method`, `url`, `headers`, `files`, `data`, `params`, `auth`, `cookies`, `hooks`, and `json`. Calling `Request.prepare()` creates a `PreparedRequest` and passes those values through its preparation pipeline. A request is therefore the right object to construct at application boundaries; it is not the object that an adapter sends.

For session-aware preparation, use `Session.prepare_request(request)` rather than `request.prepare()`. The session path merges method-level and session-level settings, combines cookie jars, and can obtain `.netrc` authentication when `trust_env` is enabled. Direct preparation deliberately does not apply that session or environment state. Prepared-request sending and environment settings are operationally important when using proxies or CA-bundle environment variables ([configuration and security](../operations/configuration-and-security.md)).

### `PreparedRequest`: normalized and editable wire representation

`PreparedRequest.prepare()` performs these steps in order:

1. **Method:** converts a supplied method to native text and uppercases it.
2. **URL:** converts byte input to text, strips leading whitespace, requires a scheme and host for HTTP-style URLs, IDNA-encodes non-ASCII host names, gives an empty path `/`, appends encoded query parameters, and requotes the reconstructed URL. Missing schemes raise `MissingSchema`; malformed or hostless URLs raise `InvalidURL`.
3. **Headers:** creates a `CaseInsensitiveDict`, validates each header, and stores the supplied spelling. Header lookup and replacement are case-insensitive while iteration preserves the casing of the last assignment. Thus `Content-Type`, `content-type`, and `CONTENT-TYPE` address the same logical header.
4. **Cookies:** turns a mapping or `CookieJar` into a `Cookie` header. Cookie generation is effectively one-shot for a prepared object unless the existing `Cookie` header is removed first.
5. **Body:** chooses JSON, streamed, multipart, form, or direct-body handling and sets length or transfer metadata where it can.
6. **Authentication and hooks:** applies authentication last so an authenticator sees the fully prepared request and can change its headers or body; content length is recomputed after authentication. Hooks are then registered.

The prepared object is intentionally mutable for advanced use, such as changing `prepped.body` or deleting/replacing a header immediately before `Session.send(prepped)`. Because those fields describe the wire request, changing a body without making its `Content-Length` consistent is unsafe; use the preparation pipeline or recompute the metadata when changing it.

## Body encoding invariants

`PreparedRequest.body` is the body representation supplied to the transport; it is not always an in-memory `bytes` value.

- `json=` is serialized with the configured JSON library, rejects non-standard numeric values, encodes the result as UTF-8 bytes, and supplies `Content-Type: application/json` unless already specified. JSON request serialization errors become `InvalidJSONError`.
- Mapping or tuple-sequence `data=` is URL-form encoded. It omits `None` values and preserves repeated keys supplied as sequences. The default content type is `application/x-www-form-urlencoded`.
- `files=` creates a multipart body using file names, file-like objects, optional content types, and optional per-part headers. File uploads and streamed iterable bodies are mutually exclusive.
- A non-string iterable can remain a streamed body. If its length is known, preparation sets `Content-Length`; otherwise it uses `Transfer-Encoding: chunked`. File-like bodies record their current position so redirect handling can attempt to rewind them.
- A body with a known nonzero length gets `Content-Length`. For body-capable methods with no body, preparation supplies `Content-Length: 0`; `GET` and `HEAD` do not receive that default.

These distinctions matter when selecting a memory-safe upload/download strategy; see [streaming and encoding](../workflows/streaming-and-encoding.md).

## Response state and ownership

A new `Response` starts with no status, an empty case-insensitive header mapping, no raw stream, no content, an empty redirect `history`, an empty response cookie jar, and a zero `elapsed` duration. Adapters populate `status_code`, `reason`, `url`, `headers`, `raw`, and `request`. `elapsed` measures sending the first request byte through completion of response-header parsing; consuming the body does not change it.

`response.request` is the exact `PreparedRequest` used for that response. `response.history` contains redirect responses from oldest to newest, excluding the final response; the session redirect resolver consumes and closes each intermediate response before following its `Location`. Redirect limits raise `TooManyRedirects`. `response.next` can expose a prepared next request while redirect processing is being staged.

## Body access: bytes, text, JSON, and raw streaming

The body has deliberately distinct access modes:

| Access | Result and behavior |
| --- | --- |
| `response.content` | Fully consumed, transfer-decoded bytes. It joins `iter_content()` output and caches the result. If the response has already been consumed through a non-cacheable stream, attempting this property raises `RuntimeError`. |
| `response.text` | Unicode text decoded from `content`. An explicit `response.encoding` wins; otherwise Requests uses apparent encoding detection. Invalid or unavailable codec lookups fall back to replacement decoding. Set `encoding` before reading when application knowledge is better than HTTP metadata. |
| `response.json(**kwargs)` | A Python value decoded from the response. It may use BOM/UTF detection on bytes before falling back to `text`, and wraps decoder failures as `requests.exceptions.JSONDecodeError`. Valid JSON does not imply a successful HTTP status. |
| `response.iter_content(chunk_size, decode_unicode)` | An iterator of chunks. With an open raw stream it avoids loading the entire body, asks urllib3 to decode content transfer encodings, and can decode chunks to text. Once cached, it iterates slices of cached bytes. |
| `response.iter_lines(...)` | A non-reentrant line iterator built on `iter_content`; it carries a partial final line between chunks. |
| `response.raw` | The underlying file-like/urllib3 response stream. It is an undecoded byte stream intended for advanced use and requires `stream=True` for public use. Callers own the streaming lifecycle and should close the response. |

`gzip` and `deflate` are decoded by `iter_content`; `raw` does not transform the returned bytes. For normal downloads, iterate `iter_content()` and write chunks rather than using `raw` directly. With `stream=True`, headers arrive first and the connection stays open until content is consumed or the response is closed. Iterating a consumed, non-cached stream raises `StreamConsumedError`; transport failures can surface as `ChunkedEncodingError`, `ContentDecodingError`, connection errors, or TLS errors.

```python
response = requests.get(url, stream=True)
with open(filename, "wb") as output:
    for chunk in response.iter_content(chunk_size=128):
        output.write(chunk)
```

## Status semantics and failures

`response.status_code` is the authoritative numeric HTTP result. `response.ok` and `bool(response)` mean the status is below 400; they do **not** mean exactly `200 OK`. They internally call `raise_for_status()`, which raises `HTTPError` for 400–499 client errors and 500–599 server errors, including status, reason, and URL and attaching the response to the exception. Use `raise_for_status()` when an operation requires success, or inspect the status explicitly when handling expected errors.

JSON parsing is independent of status checking: an error response can contain valid JSON and `response.json()` will return it. Conversely, an empty or invalid body raises `JSONDecodeError` even if the HTTP status is successful. This separation lets callers inspect structured error details without confusing content validity with HTTP success.

Other important preparation and consumption failures include `MissingSchema` and `InvalidURL` for unusable URLs, `InvalidHeader` for invalid header values, `InvalidJSONError` for request JSON serialization, `StreamConsumedError` or `RuntimeError` for an exhausted body, `TooManyRedirects` for redirect loops/limits, and decoding or connection exceptions while consuming a stream.

## Focused implementation tests

The model's contracts are exercised by tests that are useful when changing it:

- `tests/test_requests.py::test_json_encodes_as_bytes` protects the invariant that JSON request bodies reach the transport as bytes.
- The prepared-copy and URL preparation tests verify that prepared state is copyable and that Unicode hosts/paths are normalized consistently.
- Redirect tests use `RedirectSession` to verify that each followed response carries the updated prepared request and that method changes follow redirect semantics.
- `tests/test_structures.py::TestCaseInsensitiveDict` verifies case-insensitive lookup, deletion, equality, casing preservation, and copying—the behavior relied on by request and response headers.

The source of truth for the object behavior is `src/requests/models.py`; `src/requests/structures.py` supplies the header mapping and `src/requests/exceptions.py` defines the public failure taxonomy.

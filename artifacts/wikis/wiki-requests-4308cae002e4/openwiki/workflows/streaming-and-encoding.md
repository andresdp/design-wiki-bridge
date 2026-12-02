---
type: workflow guide
title: Uploads, Downloads, and Content Decoding
description: How Requests prepares form, JSON, multipart, file-like, generator, and chunked request bodies, then streams, decompresses, decodes, and releases response content. Covers rewindability, raw access, encoding and JSON failures, and the tests that define these boundaries.
tags: [uploads, downloads, streaming, encoding, json, multipart]
verified:
  - by: openwiki/0.9.0
    at: 2026-11-17T14:27:38.275Z
sources:
  - id: openwiki-source-e4bdfb6e0ab0d62c0db6c05f
    resource: repo://docs/user/advanced.rst
  - id: openwiki-source-64b30f5f2fadfa564d3e2c53
    resource: repo://docs/user/quickstart.rst
  - id: openwiki-source-837988865e770021aeec46db
    resource: repo://src/requests/adapters.py
  - id: openwiki-source-b6f4d01c173da599e6eab8b8
    resource: repo://src/requests/exceptions.py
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

# Uploads, Downloads, and Content Decoding

Requests has two deliberately separate streaming decisions:

* **Request streaming** keeps an upload source iterable instead of materializing it. A file-like object can have a known byte length; a generator normally cannot.
* **Response streaming** is selected with `stream=True`. The adapter obtains headers without preloading the body, leaving `Response.raw` open until the caller consumes or closes it.

The normal high-level APIs prepare the request and expose decoded response conveniences. `Response.raw` is the escape hatch for callers who need the undecoded byte stream.

## Preparing an upload body

`PreparedRequest.prepare_body(data, files, json)` chooses the representation before the adapter sends it:

```mermaid
flowchart TD
    Start["data, files, or json"] --> Json{"json supplied and no data?"}
    Json -->|yes| JsonBytes["serialize JSON as UTF-8 bytes"]
    Json -->|no| Iterable{"iterable but not string, list, tuple, or mapping?"}
    Iterable -->|yes| Stream["retain iterable as body"]
    Stream --> Length{"byte length available?"}
    Length -->|yes| CL["Content-Length"]
    Length -->|no| TE["Transfer-Encoding: chunked"]
    Iterable -->|no| Files{"files supplied?"}
    Files -->|yes| Multipart["encode multipart/form-data"]
    Files -->|no| Form["encode parameters or retain string/file-like body"]
    JsonBytes --> Headers["set body and content headers"]
    CL --> Headers
    TE --> Headers
    Multipart --> Headers
    Form --> Headers
```

*Caption: Body preparation selects JSON, multipart, ordinary form data, or an iterable upload and then chooses length-delimited versus chunked framing.*

### Forms, JSON, and multipart

Mappings and sequences supplied as `data` are URL-encoded and receive `application/x-www-form-urlencoded` unless a caller already supplied a content type. `json=` is serialized with `allow_nan=False`, encoded as UTF-8 bytes, and gets `application/json`; serialization `ValueError` becomes `InvalidJSONError`. `json=` is only used when `data` is falsey, so callers should not combine competing body sources.

`files=` takes the multipart path. The encoder builds the complete multipart body and content type, including its boundary, then computes `Content-Length` when possible. File tuples may carry a filename, file-like value, content type, and headers; multiple entries can use the same form field. For large multipart uploads, the built-in path is not a streaming multipart encoder; the user documentation points to `requests-toolbelt` for that requirement. Open files in binary mode so byte length and transmitted content agree.

### File-like objects, generators, and chunked framing

An iterable that is not a string, list, tuple, or mapping is retained as the body. Requests records a file-like object's current `tell()` position so redirects can replay it. If `super_len()` finds a length, preparation sets `Content-Length`; otherwise it sets `Transfer-Encoding: chunked`. A generator therefore sends incrementally without first loading it into memory. `files` and an iterable body are mutually exclusive and raise `NotImplementedError`.

The adapter independently derives its `chunked` flag from the absence of a body length header and passes the body to urllib3 with `preload_content=False`. Chunked transfer encoding is HTTP framing performed by the transport; yielded application chunks are not a promise that the peer sees identical chunk boundaries. A body that has already been consumed is safe to retry only when it can be rewound. On redirects, Sessions calls `rewind_body()` for a recorded seek position; a missing or failing `seek()` raises `UnrewindableBodyError` rather than silently replaying the wrong bytes.

## Consuming a response

The response starts with `_content=False` and `_content_consumed=False`. With default `stream=False`, the request machinery eventually consumes the body. With `stream=True`, only headers are available initially and the connection remains occupied until the body is exhausted or the response is closed.

<!-- openwiki: mermaid parse failed and this diagram was converted to a text fence so it does not break rendering. Fix the diagram source and restore the mermaid fence. Parser error: Heuristic: a semicolon inside a label breaks rendering; rephrase the label. -->
```text
flowchart TD
    Headers["response headers and raw stream"] --> Mode{"how is the body requested?"}
    Mode -->|"raw.read()"| Raw["raw bytes; no Requests decoding"]
    Mode -->|"content"| All["iter_content then join all bytes"]
    Mode -->|"iter_content"| Chunks["read transport chunks"]
    Chunks --> Inflate["urllib3 decode_content=True"]
    Inflate --> Decode{"decode_unicode?"}
    Decode -->|no| Bytes["yield bytes"]
    Decode -->|yes with encoding| Text["incremental decoder, errors=replace"]
    Decode -->|yes without encoding| Bytes
    All --> Bytes
    Bytes --> TextProperty["text chooses declared or apparent encoding"]
    Bytes --> JsonProperty["json detects UTF-8, UTF-16, or UTF-32, then parses"]
    Raw --> Close["caller must consume or close"]
    Text --> Close
    Bytes --> Close
```

*Caption: Response access branches between untouched raw bytes, transport-decoded chunks, complete content, text, and JSON while preserving explicit resource-release responsibility.*

### `raw`, `content`, and `iter_content`

Use `r.raw` only when the raw wire-level stream is needed and the request used `stream=True`. It is a file-like urllib3 response and does not apply Requests' content decoding. The preferred download pattern is `for chunk in r.iter_content(chunk_size=...)`: it asks urllib3 to decode supported transfer/content encodings such as gzip and deflate, then yields bytes. `chunk_size=None` follows the received chunk sizes for a streamed response; an integer bounds reads, but returned item sizes can still differ when decoding is involved. `iter_lines()` builds line boundaries over `iter_content()` and is not re-entrant safe.

`r.content` consumes and joins the response into bytes. Once consumption is recorded, another attempt to stream a response whose cached content is not available raises `StreamConsumedError`; accessing `content` after a failed or already-consumed raw stream can instead raise the response's runtime consumed-content error. Do not mix independent consumers casually: an iterator advances the underlying stream.

### Text and JSON decoding

`r.text` first honors `r.encoding`, normally inferred from the response `Content-Type` (`charset`, ISO-8859-1 for generic `text/*`, and UTF-8 for JSON without a charset). If no encoding is set, it uses `apparent_encoding` from `charset_normalizer` or `chardet` when available, otherwise UTF-8. Decoding uses replacement for malformed byte sequences; an unknown or unusable codec falls back to Python's default decoding with replacement rather than exposing a decoding exception.

`r.iter_content(decode_unicode=True)` uses an incremental decoder, so a multibyte character split across transport chunks is handled across iterations. If no response encoding is known, it leaves chunks as bytes. For `r.json()`, short bodies or bodies with an explicit encoding are parsed through `r.text`; otherwise Requests detects BOM/null patterns for UTF-8/16/32, decodes, and parses. Unicode decoding or JSON syntax failures are normalized to `requests.exceptions.JSONDecodeError`. Valid JSON does not imply an HTTP success—check `raise_for_status()` or `status_code` separately.

Transport failures are normalized while iterating: malformed chunk framing becomes `ChunkedEncodingError`, decompression failure becomes `ContentDecodingError`, and read timeout or TLS failures become the corresponding Requests connection/SSL exceptions. These failures can occur at iteration time, not necessarily when headers are received.

## Release the connection

A streamed response owns a live connection. Reading all content lets urllib3 release it to the pool; partial reads do not. Call `r.close()` after abandoning a body, or use a context manager:

```python
with requests.get(url, stream=True) as r:
    for chunk in r.iter_content(chunk_size=128):
        destination.write(chunk)
```

`Response.close()` closes the raw stream when content was not consumed and releases the underlying connection. After close, the raw object must not be accessed. This lifecycle matters for connection-pool reuse and is why conditional downloads should use `with` even when a size check may skip the body.

## Focused behavioral checks

The low-level tests verify that a generator upload receives `Transfer-Encoding: chunked`, that invalid incoming chunk framing raises `ChunkedEncodingError`, and that custom `Host` handling is preserved for chunked requests. Response tests cover byte-size validation, streamed and cached Unicode decoding, and translation of urllib3 protocol, decompression, timeout, and TLS errors. Request tests also assert that known-length file-like bodies use `Content-Length`, unknown-length generators do not set it, and JSON request data is accepted. These tests are the useful safety net when changing body preparation, adapter streaming flags, or response decoding.

Related concepts: [Request and response model](../concepts/request-response-model.md) and [Session and transport architecture](../architecture/session-transport.md). Test conventions are described in [Behavior and test harness](../testing/behavior-and-test-harness.md).

# Files

- [Redirect, Authentication, and Credential Safety Workflows](redirects-and-auth.md) - How Requests normalizes and follows redirects, changes methods and bodies, protects Authorization headers, persists cookies, and records redirect history. Also covers netrc, Basic and Digest authentication, replay limits, rewind requirements, and the tests that define edge-case behavior.
- [Uploads, Downloads, and Content Decoding](streaming-and-encoding.md) - How Requests prepares form, JSON, multipart, file-like, generator, and chunked request bodies, then streams, decompresses, decodes, and releases response content. Covers rewindability, raw access, encoding and JSON failures, and the tests that define these boundaries.

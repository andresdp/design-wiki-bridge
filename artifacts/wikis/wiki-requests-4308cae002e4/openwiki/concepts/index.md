# Files

- [Request, PreparedRequest, and Response Model](request-response-model.md) - Defines how Requests turns caller input into a normalized, wire-ready PreparedRequest and exposes the resulting Response. Covers URL and header normalization, body encoding, bytes and text access, JSON, streaming, redirects, and status failures.
- [Session State, Settings, Hooks, and Cookies](session-state-and-cookies.md) - How Requests separates persistent Session configuration from per-request inputs, merges their settings, and carries cookies and hooks through preparation, sending, and redirects. Includes lifecycle cleanup and the prepared-request path that bypasses Session state unless explicitly used.

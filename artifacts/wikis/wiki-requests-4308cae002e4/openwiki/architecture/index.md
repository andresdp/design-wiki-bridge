# Files

- [Request Lifecycle and Control Flow](request-lifecycle.md) - Explains how Requests turns module-level helper calls and Session state into prepared HTTP messages, transport responses, hooks, cookies, redirects, and final Response objects. Covers preparation order, streaming, redirect safety, and failure propagation.
- [Sessions, Adapters, and Connection Transport](session-transport.md) - Explains how a Requests Session owns defaults and selects transport adapters, and how HTTPAdapter turns a PreparedRequest into a pooled urllib3 exchange. Covers TLS and proxy selection, retries, response construction, extension hooks, and cleanup.

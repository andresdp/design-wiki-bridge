# Files

- [Application, Routing, Blueprints, and Resource Model](application-model.md) - Explains how Flask application and blueprint objects collect setup state, resources, routes, endpoints, and URL adapters. Documents registration control flow and the setup-before-first-request invariant that makes the assembled application consistent.
- [Configuration, Resources, Sessions, Templates, and JSON](configuration-and-state.md)
- [Flask Architecture and Ownership Boundaries](overview.md) - Flask exposes a small public package surface around an explicit application object, while separating sans-I/O registration and routing policy from the concrete WSGI runtime. This page explains where blueprints, Werkzeug, wrappers, and extension hooks belong, and which layer owns each responsibility.
- [WSGI Runtime, Contexts, and Dispatch Engine](request-runtime.md) - The concrete Flask request path from a WSGI environ through context binding, routing, handlers, response finalization, teardown, and signals. Explains contextvars-backed proxies, exception paths, and how ensure_sync runs async handlers without turning Flask into an ASGI runtime.

# AGENTS.md — app_backend

If you change backend OpenAPI schema, run:

```bash
metta dev generate-api-types
metta pytest app_backend/tests/test_openapi_staleness.py
```

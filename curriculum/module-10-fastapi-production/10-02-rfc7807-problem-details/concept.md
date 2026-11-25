## Concept: RFC 7807 `ProblemDetail` Error Contracts in FastAPI

Returning inconsistent error JSON shapes (`{"msg": ...}` vs `{"detail": [...]}`) forces API clients to write brittle error parsers. **RFC 7807** (`application/problem+json`) standardizes every HTTP error around:
* `type` (URI identifying the error class, e.g. `"urn:problem:not-found"`)
* `title` (short human summary)
* `status` (HTTP status code)
* `detail` (instance-specific message)
* `instance` (`request.url.path`)
* optional `errors` (structured field validation errors on `422`)

```python
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(ItemMissingError)
async def handle_missing(request: Request, exc: ItemMissingError) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        media_type="application/problem+json",
        content={
            "type": "urn:problem:item-missing",
            "title": "Resource Not Found",
            "status": 404,
            "detail": str(exc),
            "instance": request.url.path,
        },
    )

@app.exception_handler(RequestValidationError)
async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    safe_errors = [
        {"loc": list(e.get("loc", ())), "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
        for e in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        media_type="application/problem+json",
        content={
            "type": "urn:problem:validation-error",
            "title": "Validation Failed",
            "status": 422,
            "detail": "Request validation failed",
            "instance": request.url.path,
            "errors": safe_errors,
        },
    )
```

### Challenge
Using the pre-defined domain problem classes in `errors.py` (`DomainProblemError`, `NotFoundError`, `ConflictError`, `ForbiddenError`), implement `register_problem_handlers(app)` in `errors.py` (returning `application/problem+json` for `DomainProblemError` AND `RequestValidationError` -> `422` with `"type": "urn:problem:validation-error"` and `errors` list) and wire the `/orders` routes in `app.py`.

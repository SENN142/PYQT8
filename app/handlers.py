from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.exceptions import CustomExceptionA, CustomExceptionB
from app.logging_config import log_error
from app.schemas import ErrorResponse, ProblemDetails, ValidationErrorDetail


async def custom_exception_a_handler(request: Request, exc: CustomExceptionA):
    await log_error(request, exc, exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            status_code=exc.status_code,
            error_type="CustomAError",
            message=exc.message,
        ).model_dump(),
    )


async def custom_exception_b_handler(request: Request, exc: CustomExceptionB):
    await log_error(request, exc, exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            status_code=exc.status_code,
            error_type="CustomBError",
            message=exc.message,
        ).model_dump(),
    )


async def global_exception_handler(request: Request, exc: Exception):
    await log_error(request, exc, 500)
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=500,
        headers={"X-Request-ID": request_id} if request_id else None,
        content=ErrorResponse(
            status_code=500,
            error_type="InternalServerError",
            message="Internal Server Error",
        ).model_dump(),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    await log_error(request, exc, 422)
    errors = [
        ValidationErrorDetail(
            field=".".join(str(loc) for loc in error["loc"]),
            message=error["msg"],
            code=error["type"],
        )
        for error in exc.errors()
    ]
    problem = ProblemDetails(instance=request.url.path, errors=errors or None)
    return JSONResponse(
        status_code=422,
        content=problem.model_dump(),
        media_type="application/problem+json",
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    await log_error(request, exc, exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content=ErrorResponse(
            status_code=exc.status_code,
            error_type="HTTPException",
            message=exc.detail if isinstance(exc.detail, str) else "HTTP error",
            details=None if isinstance(exc.detail, str) else exc.detail,
        ).model_dump(),
    )

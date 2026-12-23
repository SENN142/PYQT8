from typing import Any
from pydantic import BaseModel, EmailStr, Field


class ErrorResponse(BaseModel):
    status_code: int
    error_type: str
    message: str
    details: Any = None


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    age: int = Field(..., gt=18)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=16)
    phone: str | None = "Unknown"


class ValidationErrorDetail(BaseModel):
    field: str
    message: str
    code: str


class ProblemDetails(BaseModel):
    type: str = "https://example.com/problems/validation-error"
    title: str = "Validation Error"
    status: int = 422
    detail: str = "The request body failed validation."
    instance: str
    errors: list[ValidationErrorDetail] | None = None

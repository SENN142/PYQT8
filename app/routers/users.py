from fastapi import APIRouter
from app.schemas import UserCreate, ProblemDetails, ValidationErrorDetail

router = APIRouter(prefix="/users", tags=["users"])

# Inline the nested Pydantic schema so OpenAPI does not reference a missing $defs root.
problem_schema = ProblemDetails.model_json_schema()
problem_schema.pop("$defs", None)
problem_schema["properties"]["errors"]["anyOf"][0]["items"] = ValidationErrorDetail.model_json_schema()


@router.post(
    "/register",
    responses={
        422: {
            "description": "Validation Error",
            "content": {
                "application/problem+json": {
                    "schema": problem_schema,
                    "example": ProblemDetails(
                        instance="/users/register",
                        errors=[
                            ValidationErrorDetail(
                                field="body.age",
                                message="Input should be greater than 18",
                                code="greater_than",
                            ),
                            ValidationErrorDetail(
                                field="body.email",
                                message="Value is not a valid email address",
                                code="value_error",
                            ),
                        ],
                    ).model_dump(),
                },
            },
        },
    },
)
async def register(user: UserCreate):
    return {"username": user.username, "email": user.email}

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request
from app.exceptions import CustomExceptionA, CustomExceptionB
from app.logging_config import log_echo

router = APIRouter(prefix="/test", tags=["error tests"])


@router.get("/a/{value}")
async def trigger_a(value: int):
    if value < 0:
        raise CustomExceptionA("Value cannot be negative (CustomA)")
    return {"message": f"OK, value={value}"}


@router.get("/b/{item_id}")
async def trigger_b(item_id: int):
    if item_id > 100:
        raise CustomExceptionB(f"Item {item_id} not found")
    return {"message": f"Item {item_id} exists"}


@router.get("/boom")
async def boom():
    raise RuntimeError("Unexpected internal error")


@router.get("/http")
async def trigger_http_error():
    raise HTTPException(status_code=403, detail="Access denied")


@router.post("/echo")
async def echo(request: Request, payload: Any = Body(...)):
    await log_echo(request)
    return payload

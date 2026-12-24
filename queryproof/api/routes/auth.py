from fastapi import APIRouter

from ..dependencies import Users, Viewer
from ..shapes import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201)
async def register(body: RegisterIn, controller: Users) -> UserOut:
    return await controller.register(body)


@router.post("/login")
async def log_in(body: LoginIn, controller: Users) -> TokenOut:
    return await controller.log_in(body)


@router.get("/me")
async def me(user: Viewer, controller: Users) -> UserOut:
    return await controller.me(user)

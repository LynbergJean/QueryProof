from uuid import UUID

from fastapi import APIRouter

from ..dependencies import Admin, Limit, Offset, Users
from ..shapes import RoleIn, UserOut

router = APIRouter(prefix="/users", tags=["users"])


@router.get("")
async def list_users(
    admin: Admin, controller: Users, limit: Limit = 50, offset: Offset = 0
) -> list[UserOut]:
    return await controller.list_users(limit, offset)


@router.patch("/{user_id}")
async def change_role(user_id: UUID, body: RoleIn, admin: Admin, controller: Users) -> UserOut:
    return await controller.change_role(admin, user_id, body)


@router.delete("/{user_id}", status_code=204)
async def delete_user(user_id: UUID, admin: Admin, controller: Users) -> None:
    await controller.delete_user(admin, user_id)

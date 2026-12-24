from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .controllers.queries import QueryController
from .controllers.tables import TableController
from .controllers.users import UserController
from .errors import Forbidden, Unauthorized
from .records import ROLES, Role, User
from .repositories.queries import QueryRepository
from .repositories.tables import TableRepository
from .repositories.users import UserRepository
from .services.queries import QueryService
from .services.tables import TableService
from .services.users import UserService

bearer = HTTPBearer(auto_error=False)


def table_controller(request: Request) -> TableController:
    return TableController(TableService(TableRepository(request.app.state.guide)))


def user_repository(request: Request) -> UserRepository:
    return UserRepository(request.app.state.pool)


def user_controller(
    request: Request, users: Annotated[UserRepository, Depends(user_repository)]
) -> UserController:
    return UserController(UserService(users, request.app.state.tokens))


def query_controller(request: Request) -> QueryController:
    state = request.app.state
    return QueryController(
        QueryService(
            QueryRepository(state.pool), state.guide.tables, state.settings.max_active_queries
        )
    )


async def current_user(
    request: Request,
    users: Annotated[UserRepository, Depends(user_repository)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise Unauthorized("Log in first.")
    user = await users.find_by_id(request.app.state.tokens.read(credentials.credentials))
    if user is None:
        raise Unauthorized("This account no longer exists.")
    return user


def require_role(lowest: Role):
    async def check(user: Annotated[User, Depends(current_user)]) -> User:
        if ROLES.index(user.role) < ROLES.index(lowest):
            raise Forbidden(f"This needs the {lowest} role. Yours is {user.role}.")
        return user

    return check


Tables = Annotated[TableController, Depends(table_controller)]
Users = Annotated[UserController, Depends(user_controller)]
Queries = Annotated[QueryController, Depends(query_controller)]
Viewer = Annotated[User, Depends(require_role("viewer"))]
Developer = Annotated[User, Depends(require_role("developer"))]
Admin = Annotated[User, Depends(require_role("admin"))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]

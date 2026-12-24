import argparse
import asyncio
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from queryproof.api.repositories.users import UserRepository
from queryproof.api.security import hash_password
from queryproof.api.settings import Settings
from queryproof.api.shapes import RegisterIn
from queryproof.api.store import create_tables, make_pool


async def make_admin(users: UserRepository, email: str) -> None:
    user = await users.find_by_email(email.lower())
    if user:
        await users.set_role(user.id, "admin")
        print(f"{user.email} is now an admin.")
        return
    account = RegisterIn(email=email, password=getpass.getpass("Password, 12 or more characters: "))
    password_hash = await hash_password(account.password)
    await users.create(account.email.lower(), password_hash, "admin")
    print(f"Created the admin {account.email.lower()}.")


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create the app's own tables. Safe to run again: nothing is dropped."
    )
    parser.add_argument("--admin", metavar="EMAIL", help="also create this admin, or promote them")
    args = parser.parse_args()
    async with make_pool(Settings.from_env()) as pool:
        await create_tables(pool)
        print("The app's tables are ready.")
        if args.admin:
            await make_admin(UserRepository(pool), args.admin)


if __name__ == "__main__":
    asyncio.run(main())

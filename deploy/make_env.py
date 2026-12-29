"""Write the server's settings file from .env.example, with new random passwords.

    python3 deploy/make_env.py 13-219-149-188.sslip.io

Run it once on the server, from the project folder. It never replaces a settings file
that is already there, and it leaves GEMINI_API_KEY empty for you to fill in.
"""

import pathlib
import secrets
import sys


def password() -> str:
    return "Qp" + secrets.token_urlsafe(18).replace("-", "x").replace("_", "y") + "9"


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Give the site address, such as 13-219-149-188.sslip.io")
    target = pathlib.Path(".env")
    if target.exists():
        raise SystemExit("A settings file is already there; it was left as it is.")
    values = {
        "ORACLE_DSN": "localhost:1521/FREEPDB1",
        "ORACLE_SYSTEM_PASSWORD": password(),
        "QP_OWNER_PASSWORD": password(),
        "QP_READER_PASSWORD": password(),
        "GEMINI_API_KEY": "",
        "JWT_SECRET_KEY": secrets.token_urlsafe(48),
        "MONGO_MAIN_DB_NAME": "queryproof",
        "SITE_ADDRESS": sys.argv[1],
    }
    lines = []
    for line in pathlib.Path(".env.example").read_text().splitlines():
        key, separator, _ = line.partition("=")
        lines.append(f"{key}={values.pop(key)}" if separator and key in values else line)
    lines += [f"{key}={value}" for key, value in values.items()]
    target.write_text("\n".join(lines) + "\n")
    target.chmod(0o600)
    print("Settings file written. Now add your GEMINI_API_KEY to it.")


if __name__ == "__main__":
    main()

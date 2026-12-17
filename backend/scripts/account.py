"""Create, reset or revoke a local DocMind account from the backend directory."""

from __future__ import annotations

import argparse
import getpass
import sys

from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    from models.contracts import Principal
    from services.accounts import AccountStore
    from services.settings import settings

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    roles = parser.add_mutually_exclusive_group(required=True)
    roles.add_argument("--admin", action="store_true")
    roles.add_argument("--categories", nargs="+", choices=settings.categories)
    roles.add_argument("--remove", action="store_true")
    parser.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args()
    store = AccountStore(settings.data_dir / "accounts.sqlite")
    if args.remove:
        store.remove(args.username)
        return
    user = Principal(username=args.username, admin=args.admin, categories=args.categories or [])
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password (12+ characters): ")
        if password != getpass.getpass("Confirm password: "):
            parser.error("Passwords differ.")
    try:
        store.save(user, password)
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

import argparse
import getpass
import sys
from collections.abc import Callable, Sequence

from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.accounts import Email, Password
from backend.auth import hash_password
from backend.db import make_engine
from backend.schema import User


class CommitteeAccount(BaseModel):
    email: Email
    display_name: str
    password: Password


def read_password_twice() -> str:
    password = getpass.getpass("Password (at least 12 characters): ")
    if getpass.getpass("Repeat password: ") != password:
        raise SystemExit("passwords do not match")
    return password


def parse_arguments(arguments: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create the first committee account.")
    parser.add_argument("email")
    parser.add_argument("display_name")
    return parser.parse_args(arguments)


def create_committee(account: CommitteeAccount) -> None:
    engine = make_engine()
    with Session(engine) as database:
        database.add(
            User(
                email=account.email,
                display_name=account.display_name,
                role="committee",
                password_hash=hash_password(account.password),
            )
        )
        database.commit()
    engine.dispose()


def main(arguments: Sequence[str], read_password: Callable[[], str]) -> None:
    parsed = parse_arguments(arguments)
    create_committee(
        CommitteeAccount(
            email=parsed.email, display_name=parsed.display_name, password=read_password()
        )
    )


if __name__ == "__main__":
    main(sys.argv[1:], read_password_twice)

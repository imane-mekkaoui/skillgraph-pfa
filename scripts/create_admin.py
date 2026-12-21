"""Crée un compte administrateur avec un mot de passe saisi au terminal."""

import argparse
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv

from api.accounts import AccountError, create_admin, init_db


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    password = getpass("Mot de passe : ")
    if password != getpass("Confirmez le mot de passe : "):
        parser.error("Les mots de passe diffèrent.")

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    init_db()
    try:
        create_admin(args.name, args.email, password)
    except AccountError as exc:
        parser.error(exc.message)
    print("Compte administrateur créé.")


if __name__ == "__main__":
    main()

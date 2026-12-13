import sys
from getpass import getpass
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.api.app.passwords import hash_password
from services.api.app.review_store import connection


def main():
    email = input("Account email: ").strip().lower()
    if (
        len(email) > 254
        or email.count("@") != 1
        or any(character.isspace() for character in email)
        or not all(email.split("@"))
    ):
        raise SystemExit("Enter a valid email address.")

    password = getpass("New password (12–128 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    try:
        encoded = hash_password(password)
    except ValueError as error:
        raise SystemExit(str(error))

    with connection() as conn:
        result = conn.execute(
            """
            INSERT INTO app_users (id, email, password_hash)
            VALUES (%s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            RETURNING id
            """,
            (uuid4(), email, encoded),
        ).fetchone()

    if result is None:
        print("Account already exists; its password was not changed.")
    else:
        print("Account created. Password stored as a salted hash.")


if __name__ == "__main__":
    main()

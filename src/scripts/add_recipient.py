import sys

from src.spotpulse.core.database import SessionLocal
from src.spotpulse.repositories.recipients_repository import RecipientsRepository


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Usage: python -m src.scripts.add_recipient <email> [name]")
    email = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else None

    with SessionLocal() as db:
        recipient = RecipientsRepository(db).add(email, name)
        db.commit()
        print(f"Recipient {recipient.email} (id {recipient.id})")


if __name__ == "__main__":
    main()
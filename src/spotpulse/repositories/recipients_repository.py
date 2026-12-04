from sqlalchemy import select
from sqlalchemy.orm import Session

from src.spotpulse.models import Recipients

class RecipientsRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self) -> list[Recipients]:
        return list(self.db.scalars(select(Recipients).order_by(Recipients.id)))

    def get_emails(self) -> list(str):
        return list(self.db.scalars(select(Recipients.email).order_by(Recipients.id)))

    def get_by_id(self, recipient_id: int) -> Recipients | None:
        return self.db.get(Recipients, recipient_id)

    def get_by_email(self, email: str) -> Recipients | None:
        stmt = select(Recipients).where(Recipients.email == self._normalize(email))
        return self.db.scalar(stmt)

    def add(self, email: str, name: str | None = None) -> Recipients:
        existing = self.get_by_email(email)
        if existing is not None:
            return existing
        recipient = Recipients(email=self._normalize(email), name=name)
        self.db.add(recipient)
        self.db.flush()
        return recipient

    def delete(self, recipient: Recipients) -> None:
        self.db.delete(recipient)
        self.db.flush()

    @staticmethod
    def _normalize(email: str) -> str:
        return email.strip().lower()
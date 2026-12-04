from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.spotpulse.models import MailLog

class MailLogRepository:
    def __init__(self, db: Session):
        self.db = db

    def was_sent(self, delivery_date: date) -> bool:
        return self.db.get(MailLog, delivery_date) is not None

    def get_sent_at(self, delivery_date: date) -> datetime | None:
        entry = self.db.get(MailLog, delivery_date)
        return entry.sent_at if entry else None

    def mark_sent(self, delivery_date: date) -> MailLog:
        entry = self.db.get(MailLog, delivery_date)
        if entry is None:
            entry = MailLog(delivery_date=delivery_date)
            self.db.add(entry)
            self.db.flush()
        return entry

    def list_sent(self, start: date, end: date) -> list[MailLog]:
        stmt = (
            select(MailLog)
            .where(MailLog.delivery_date.between(start, end))
            .order_by(MailLog.delivery_date)
        )
        return list(self.db.scalars(stmt))

    def delete(self, delivery_date: date) -> bool:
        entry = self.db.get(MailLog, delivery_date)
        if entry is None:
            return False
        self.db.delete(entry)
        self.db.flush()
        return True
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from src.spotpulse.models import Price

class PriceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_date(self, delivery_date: date) -> list[Price]:
        stmt = (
            select(Price)
            .where(Price.delivery_date == delivery_date)
            .order_by(Price.position)
        )
        return list(self.db.scalars(stmt))

    def get_range(self, start: date, end: date) -> list[Price]:
        """Both limits included"""
        stmt = (
            select(Price)
            .where(Price.delivery_date.between(start, end))
            .order_by(Price.delivery_date, Price.position)
        )
        return list(self.db.scalars(stmt))

    def get_slots_between(self, start: date, end: date) -> list[tuple[date, int, float]]:
        """Lightweight (delivery_date, position, price) rows. Both bounds inclusive."""
        stmt = select(Price.delivery_date, Price.position, Price.price).where(
            Price.delivery_date.between(start, end)
        )
        return [(d, pos, float(price)) for d, pos, price in self.db.execute(stmt)]

    def count_by_date(self, delivery_date: date) -> int:
        stmt = select(func.count()).select_from(Price).where(
            Price.delivery_date == delivery_date
        )
        return self.db.scalar(stmt) or 0

    def exists_for_date(self, delivery_date: date) -> bool:
        return self.count_by_date(delivery_date) > 0

    def latest_delivery_date(self) -> date | None:
        return self.db.scalar(select(func.max(Price.delivery_date)))

    def upsert_many(self, delivery_date: date, prices: dict[int, float]) -> int:
        """prices: {position, price}. Idempotent, database-independent (SQLite, MySQL)"""
        for position, value in prices.items():
            self.db.merge(
                Price(delivery_date=delivery_date, position=position, price=value)
            )
        self.db.flush()
        return len(prices)

    def delete_by_date(self, delivery_date: date) -> int:
        result = self.db.execute(
            delete(Price).where(Price.delivery_date == delivery_date)
        )
        return result.rowcount
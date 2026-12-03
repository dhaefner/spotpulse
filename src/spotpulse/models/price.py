from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Numeric, SmallInteger, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.spotpulse.core.database import Base

class Price(Base):
    """Day-Ahead-Price of a 15-minutes time slot"""

    __tablename__ = "prices"

    delivery_date: Mapped[date] = mapped_column(Date, primary_key=True)
    position: Mapped[int] = mapped_column(
        SmallInteger, primary_key=True, autoincrement=False
    )
    price: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
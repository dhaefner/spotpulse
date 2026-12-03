from datetime import date, datetime

from sqlalchemy import Date, DateTime, LargeBinary, func
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.orm import Mapped, mapped_column

from src.spotpulse.core.database import Base

class Chart(Base):
    """Rendered diagram of the day"""

    __tablename__ = "charts"

    delivery_date: Mapped[date] = mapped_column(Date, primary_key=True)
    image: Mapped[bytes] = mapped_column(LargeBinary().with_variant(MEDIUMBLOB(), "mysql"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
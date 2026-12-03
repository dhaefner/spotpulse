from datetime import date, datetime

from sqlalchemy import Date, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from src.spotpulse.core.database import Base

class MailLog(Base):
    """for which dates were already a mail sent?"""

    __tablename__ = "mail_log"

    delivery_date: Mapped[date] = mapped_column(Date, primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
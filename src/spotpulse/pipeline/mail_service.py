import logging
import smtplib
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage
from enum import Enum

from sqlalchemy.orm import Session

from src.spotpulse.core.config import settings
from src.spotpulse.pipeline.chart_service import generate_chart
from src.spotpulse.pipeline.enricher import (
    HIGH_PRICE_THRESHOLD,
    DayStats,
    SlotInfo,
    enrich,
    slots_above,
)
from src.spotpulse.pipeline.mail_builder import build_message
from src.spotpulse.pipeline.period_stats import PeriodStats, compute_period_stats
from src.spotpulse.pipeline.validator import validate_prices
from src.spotpulse.repositories.chart_repository import ChartRepository
from src.spotpulse.repositories.mail_log_repository import MailLogRepository
from src.spotpulse.repositories.price_repository import PriceRepository
from src.spotpulse.repositories.recipients_repository import RecipientsRepository

logger = logging.getLogger(__name__)

SMTP_TIMEOUT_SECONDS = 30
SMTP_SSL_PORT = 465


class MailError(Exception):
    """The daily mail cannot be sent."""


class MailStatus(Enum):
    SKIPPED = "skipped"  # already sent for this day
    SENT = "sent"


@dataclass(frozen=True)
class MailResult:
    delivery_date: date
    status: MailStatus
    sent_count: int
    failed_recipients: tuple[str, ...]


@dataclass(frozen=True)
class MailContent:
    """Everything that goes into the mail of one delivery day."""

    stats: DayStats
    period: PeriodStats
    high_slots: list[SlotInfo]
    chart: bytes


def send_daily_mail(db: Session, day: date) -> MailResult:
    """Send the daily mail to all recipients and record it in the mail log.

    Does nothing if a mail for the day was already sent. Every recipient gets
    an individual mail, so addresses are not visible to each other.

    The day is marked as sent as soon as at least one mail was delivered.
    Refused addresses are permanent failures, so retrying the whole day would
    only send duplicates to everyone else. They are logged and returned in the
    result. If nothing could be delivered, MailError is raised and nothing is
    marked, so the caller can safely retry.
    """
    log = MailLogRepository(db)
    if log.was_sent(day):
        logger.info("Mail for %s already sent, skipping", day)
        return MailResult(day, MailStatus.SKIPPED, 0, ())

    recipients = RecipientsRepository(db).get_all()
    if not recipients:
        raise MailError("No recipients configured")

    content = _load_content(db, day)

    sent = 0
    failed: list[str] = []
    with _open_connection() as smtp:
        for recipient in recipients:
            message = _build(content, day, recipient.email, recipient.name)
            try:
                smtp.send_message(message)
                sent += 1
            except smtplib.SMTPException as exc:
                failed.append(recipient.email)
                logger.error("Mail to %s failed: %s", recipient.email, type(exc).__name__)

    if sent == 0:
        raise MailError("Mail could not be delivered to any recipient")

    try:
        log.mark_sent(day)
        db.commit()
    except Exception:
        db.rollback()
        raise

    if failed:
        logger.error("Mail for %s not delivered to: %s", day, ", ".join(failed))
    logger.info("Sent mail for %s to %d recipients", day, sent)
    return MailResult(day, MailStatus.SENT, sent, tuple(failed))


def send_test_mail(db: Session, day: date, address: str) -> None:
    """Send the mail for a day to a single address. Does not touch the mail log."""
    content = _load_content(db, day)
    with _open_connection() as smtp:
        smtp.send_message(_build(content, day, address, None))


def _build(content: MailContent, day: date, address: str, name: str | None) -> EmailMessage:
    return build_message(
        sender=settings.smtp_from,
        recipient_email=address,
        recipient_name=name,
        day=day,
        stats=content.stats,
        period=content.period,
        high_slots=content.high_slots,
        chart_png=content.chart,
    )


def _load_content(db: Session, day: date) -> MailContent:
    prices_repo = PriceRepository(db)
    rows = prices_repo.get_by_date(day)
    if not rows:
        raise MailError(f"No prices stored for {day}, run the pipeline first")

    prices = {row.position: row.price for row in rows}
    validate_prices(day, prices)

    generate_chart(db, day)  # does nothing if the chart already exists
    chart = ChartRepository(db).get_image(day)
    if chart is None:
        raise MailError(f"No chart available for {day}")

    return MailContent(
        stats=enrich(day, prices),
        period=compute_period_stats(prices_repo, day),
        high_slots=slots_above(day, prices, HIGH_PRICE_THRESHOLD),
        chart=chart,
    )


def _open_connection() -> smtplib.SMTP:
    """Connect and log in. Port 465 uses implicit TLS, other ports use STARTTLS."""
    try:
        if settings.smtp_port == SMTP_SSL_PORT:
            smtp = smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS
            )
        else:
            smtp = smtplib.SMTP(
                settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS
            )
    except OSError as exc:
        raise MailError(f"Cannot connect to SMTP server: {type(exc).__name__}") from exc

    try:
        if settings.smtp_port != SMTP_SSL_PORT:
            smtp.starttls()
        smtp.login(settings.smtp_user, settings.smtp_password)
    except (smtplib.SMTPException, OSError) as exc:
        smtp.close()
        raise MailError(f"SMTP login failed: {type(exc).__name__}") from exc
    return smtp
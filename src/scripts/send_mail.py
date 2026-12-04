import argparse
import logging
from datetime import date

from src.spotpulse.core.database import SessionLocal
from src.spotpulse.pipeline.mail_service import send_daily_mail, send_test_mail
from src.spotpulse.utils.time_utils import next_delivery_date


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Send the daily price mail.")
    parser.add_argument("day", nargs="?", type=date.fromisoformat,
                        help="delivery day as YYYY-MM-DD (default: next delivery day)")
    parser.add_argument("--test-to", metavar="ADDRESS",
                        help="send only to this address and do not write the mail log")
    args = parser.parse_args()
    day = args.day or next_delivery_date()

    with SessionLocal() as db:
        if args.test_to:
            send_test_mail(db, day, args.test_to)
            print(f"Test mail for {day} sent to {args.test_to}")
        else:
            result = send_daily_mail(db, day)
            print(f"{day}: {result.status.value}, {result.sent_count} sent, "
                  f"{len(result.failed_recipients)} failed")


if __name__ == "__main__":
    main()
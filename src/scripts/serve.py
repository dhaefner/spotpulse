import argparse
import logging

from src.spotpulse.api.app import create_app
from src.spotpulse.core.config import settings


def main() -> None:
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Run the API with the Flask development server.")
    parser.add_argument("--host", default="127.0.0.1",
                        help="use 0.0.0.0 to make the API reachable from other machines")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()

    create_app().run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
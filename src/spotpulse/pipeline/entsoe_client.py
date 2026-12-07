import logging
import time
from datetime import date

import requests

from src.spotpulse.core.config import settings
from src.spotpulse.utils.time_utils import entsoe_period

logger = logging.getLogger(__name__)

DOCUMENT_TYPE_DAY_AHEAD = "A44"
MAX_ATTEMPTS = 4
TIMEOUT_SECONDS = 30

class EntsoeError(Exception):
    """Base class for all errors while fetching data."""

class EntsoeAuthError(EntsoeError):
    "API key is missing or invalid."

class EntsoeNoDataError(EntsoeError):
    """No prices are available (yet) for the requested day."""

def fetch_day_ahead_xml(day: date) -> str:
    """Fetch the day-ahead prices for a delivery day as an XML string."""
    period_start, period_end = entsoe_period(day)
    params = {
        "securityToken": settings.entsoe_api_key,
        "documentType": DOCUMENT_TYPE_DAY_AHEAD,
        "in_Domain": settings.entsoe_bidding_zone,
        "out_Domain": settings.entsoe_bidding_zone,
        "periodStart": period_start,
        "periodEnd": period_end,
    }

    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = requests.get(
                settings.entsoe_base_url, params=params, timeout=TIMEOUT_SECONDS
            )
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            logger.warning(
                "ENTSO-E attempt %d/%d failed: %s", attempt, MAX_ATTEMPTS, type(exc).__name__
            )
        else:
            if response.status_code == 401:
                raise EntsoeAuthError("ENTSO-E rejected the API key (401)")
            if response.status_code == 429 or response.status_code >= 500:
                last_error = EntsoeError(f"HTTP {response.status_code}")
                logger.warning(
                    "ENTSO-E attempt %d/%d: HTTP %d", attempt, MAX_ATTEMPTS, response.status_code
                )
            else:
                return _check_response(day, response)

        if attempt < MAX_ATTEMPTS:
            time.sleep(2 ** attempt)

    raise EntsoeError(f"ENTSO-E unreachable after {MAX_ATTEMPTS} attempts") from last_error

def _check_response(day: date, response: requests.Response) -> str:
    text = response.text

    if "Acknowledgement_MarketDocument" in text:
        if "No matching data found" in text:
            raise EntsoeNoDataError(f"No prices available for {day}")
        raise EntsoeError(f"ENTSO-E reported an error for {day}: {text[:300]}")
    if not response.ok:
        raise EntsoeError(f"HHTP {response.status_code} for {day}")

    return text
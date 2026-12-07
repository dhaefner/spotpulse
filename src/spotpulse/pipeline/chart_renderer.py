import io
from datetime import date

from matplotlib.dates import DateFormatter, HourLocator
from matplotlib.figure import Figure

from src.spotpulse.pipeline.enricher import SLOTS_PER_HOUR, DayStats
from src.spotpulse.pipeline.period_stats import PeriodStats
from src.spotpulse.utils.time_utils import MARKET_TZ, SLOT, UTC, position_to_utc

ZONE_LABEL = "DE-LU"

PRICE_COLOR = "#1f6feb"
DAY_COLOR = "#6e7781"
MONTH_COLOR = "#bf8700"
YEAR_COLOR = "#8250df"
WORKDAYS_COLOR = "#bf3989"
CHEAP_COLOR = "#2da44e"
EXPENSIVE_COLOR = "#cf222e"

# Free space reserved above the data for the legend box, as a fraction of the
# data range. Increase it if more legend entries are added.
LEGEND_HEADROOM = 0.45
LEGEND_COLUMNS = 2


def render_day_chart(
    day: date,
    prices: dict[int, float],
    stats: DayStats,
    period: PeriodStats,
) -> bytes:
    """Render the price curve of one delivery day as PNG bytes.

    Shows the 15-minute prices plus the day, month, year and workdays averages
    as horizontal lines. Minimum, maximum and cheapest hour are kept subtle.
    The legend sits in a box in a free area at the top of the plot.

    Uses the object-oriented Figure API (no pyplot), so it is safe to call from
    web server threads and keeps no global state.
    """
    positions = sorted(prices)
    # Plot in UTC so the x axis is real elapsed time (23/25 hours on DST days);
    # tick labels are formatted in market time below.
    starts = [position_to_utc(day, p) for p in positions]
    values = [prices[p] for p in positions]
    end = starts[-1] + SLOT  # the last step ends one slot after it starts

    fig = Figure(figsize=(10, 5.2), dpi=150, layout="constrained")
    ax = fig.subplots()

    # Subtle background elements first, so they stay behind the lines
    cheap_start = stats.cheapest_hour_start.astimezone(UTC)
    ax.axvspan(cheap_start, cheap_start + SLOT * SLOTS_PER_HOUR,
               color=CHEAP_COLOR, alpha=0.12, linewidth=0,
               label=f"Cheapest hour {stats.cheapest_hour_average:.2f}")
    if min(values) < 0:
        ax.axhline(0, color="black", linewidth=0.8)

    # Averages as horizontal lines
    averages = (
        (stats.average, "Day avg", DAY_COLOR, "--", ""),
        (period.month_average, "Month avg", MONTH_COLOR, "-.",
         _coverage(period.month_days_covered, period.month_days_total)),
        (period.year_average, "Year avg", YEAR_COLOR, ":",
         _coverage(period.year_days_covered, period.year_days_total)),
        (period.workdays_average_year, "Workdays avg (Mon 06:00 - Sat 06:00)",
         WORKDAYS_COLOR, (0, (5, 2, 1, 2)), ""),
    )
    drawn_values = []
    for value, label, color, linestyle, suffix in averages:
        if value is None:
            continue
        drawn_values.append(value)
        ax.axhline(value, color=color, linestyle=linestyle, linewidth=1.2,
                   alpha=0.9, label=f"{label} {value:.2f}{suffix}")

    # Price curve on top
    ax.step(starts + [end], values + [values[-1]], where="post",
            color=PRICE_COLOR, linewidth=1.8, label="Price (15 min)", zorder=3)

    # Minimum and maximum: small markers with a small label
    for slot, color, offset in (
        (stats.minimum, CHEAP_COLOR, (0, -12)),
        (stats.maximum, EXPENSIVE_COLOR, (0, 7)),
    ):
        x = slot.start.astimezone(UTC)
        ax.scatter([x], [slot.price], s=18, color=color, zorder=4)
        ax.annotate(f"{slot.price:.2f}", (x, slot.price), textcoords="offset points",
                    xytext=offset, ha="center", fontsize=7, color=color)

    # Reserve a free band above all drawn values for the legend box
    y_points = values + drawn_values
    low, high = min(y_points), max(y_points)
    span = (high - low) or 1.0
    ax.set_ylim(low - 0.06 * span, high + LEGEND_HEADROOM * span)

    ax.set_xlim(starts[0], end)
    ax.xaxis.set_major_locator(HourLocator(interval=2, tz=MARKET_TZ))
    ax.xaxis.set_major_formatter(DateFormatter("%H:%M", tz=MARKET_TZ))
    ax.set_xlabel("Time (Europe/Berlin)")
    ax.set_ylabel("EUR/MWh")
    ax.set_title(f"Day-ahead prices {ZONE_LABEL}, {day.isoformat()}")
    ax.grid(True, alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)

    # Legend box in the reserved area; price first, cheapest hour last
    handles, labels = ax.get_legend_handles_labels()
    handles = [handles[-1], *handles[1:-1], handles[0]]
    labels = [labels[-1], *labels[1:-1], labels[0]]
    ax.legend(handles, labels, loc="upper center", ncol=LEGEND_COLUMNS,
              fontsize=8, frameon=True, fancybox=True, framealpha=0.95,
              edgecolor="#d0d7de", borderpad=0.7, columnspacing=1.6)

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    return buffer.getvalue()


def _coverage(covered: int, total: int) -> str:
    """Hint shown in the legend when a period is based on incomplete data."""
    return "" if covered == total else f" ({covered}/{total} days)"
import importlib
import sys
from dataclasses import dataclass

PROG = "py -m src.cli"

@dataclass(frozen=True)
class Command:
    module: str
    description: str

COMMANDS: dict[str, Command] = {
    "daily": Command(
        "src.spotpulse.main",
        "Daily job: fetch prices, create chart, send mail (waits for the prices)",
    ),
    "send-mail": Command(
        "src.scripts.send_mail",
        "Send the mail for a day, or a test mail with --test-to",
    ),
    "backfill": Command(
        "src.scripts.backfill",
        "Load prices for given days or a range (--from/--to)",
    ),
    "add-recipient": Command(
        "src.scripts.add_recipient",
        "Add a mail recipient: <email> [name]",
    ),
    "import-legacy": Command(
        "src.scripts.import_legacy_prices",
        "One-off import of legacy prices from a SQLite file (--dry-run to check)",
    ),
    "export-year": Command(
        "src.scripts.export_year",
        "Export all prices of a year to an Excel file: <year> [-o file.xlsx]",
    ),
    "run-pipeline": Command(
        "src.scripts.run_pipeline",
        "Test run: prices, statistics and chart file for one day",
    ),
    "serve": Command(
        "src.scripts.serve",
        "Run the API (Flask development server)",
    ),
}

def _usage() -> str:
    width = max(len(name) for name in COMMANDS)
    lines = [f"Usage: {PROG} <command> [arguments]", "", "Commands:"]
    lines += [f"  {name.ljust(width)}  {command.description}" for name, command in COMMANDS.items()]
    lines += ["", f'Run "{PROG} <command> --help" for the arguments of a command.']
    return "\n".join(lines)

def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv

    if not argv or argv[0] in ("-h", "--help", "help"):
        print(_usage())
        return 0

    name, *rest = argv
    command = COMMANDS.get(name)
    if command is None:
        print(f"Unknown command: {name}\n", file=sys.stderr)
        print(_usage(), file=sys.stderr)
        return 2

    module = importlib.import_module(command.module)

    sys.argv = [f"{PROG} {name}", *rest]
    result = module.main()
    return result if isinstance(result, int) else 0

if __name__ == "__main__":
    sys.exit(main())
# Contributing to SpotPulse

Thanks for your interest in SpotPulse! Bug reports, ideas and pull requests are welcome.

## Reporting bugs and suggesting features

Open an issue and describe:

- what you expected and what happened instead
- the command you ran and the delivery day involved (for example `python -m src.cli daily 2026-12-04`)
- the relevant part of the log, with `LOG_LEVEL=DEBUG` if needed

**Never post secrets.** Remove API keys, passwords, SMTP data and recipient email addresses from
logs, screenshots and configuration before sharing them.

If you found a security problem, do not open a public issue. Use the private vulnerability
reporting of the GitHub repository instead (Security tab).

## Development setup

1. Fork and clone the repository.
2. Create a virtual environment and install the dependencies:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate          # Windows
   # source .venv/bin/activate     # Linux / macOS
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and fill in your own values. You need your own ENTSO-E API token and
   a database. The `docker-compose.yaml` starts a MySQL container (`docker compose up -d mysql`).
4. Create the database schema:

   ```bash
   alembic upgrade head
   ```

5. Check that everything works, for example with a test run for one day:

   ```bash
   python -m src.cli run-pipeline 2026-12-04
   ```

See the [README](README.md) for all commands and the Docker setup.

## Making changes

- Create a branch from `main`, for example `feature/short-description` or `fix/short-description`.
- Keep a pull request focused on one topic.
- If you change behavior, update the README as well.

### Conventions

- **Language:** code, comments, docstrings, log messages and error messages are written in English.
- **Style:** use type hints, keep functions small, and follow the structure of the existing modules.
- **Commit messages:** use a short prefix and an imperative summary, for example
  `feat: add price alert`, `fix: handle empty ENTSO-E response` or `docs: update README`.
  Other prefixes in use are `chore` and `refactor`.

### Architecture rules

- **Database access** goes through the repositories. They only `flush()`, the caller commits.
  This keeps a pipeline run atomic.
- **Schema changes** need an Alembic migration (`alembic revision --autogenerate -m "..."`).
  Check the generated migration before committing it.
- **Time handling:** delivery days are defined in market time (Europe/Berlin), positions are 1-based
  and a day has 96 slots, or 92 / 100 on clock-change days. Use `utils/time_utils.py` instead of
  calculating times yourself.
- **Idempotency:** every step (prices, chart, mail) must be safe to run again and skip finished work.
- **Validate before storing:** data from ENTSO-E must pass the parser and validator before it is written.
- **Settings:** a new setting goes into `core/config.py`, `.env.example` and, for Docker, into the `x-app`
  block of `docker-compose.yaml`.
- **CLI commands:** add a new command to `COMMANDS` in `src/cli.py`. The module needs a `main()` function
  without parameters that reads its arguments from `sys.argv`.

## Checking your change

There is no automated test suite yet. Before opening a pull request, run the affected command yourself
and describe in the pull request how you checked it. If you changed the Docker setup, also build the image:

```bash
docker compose build
```

## Pull requests

1. Push your branch to your fork and open a pull request against `main`.
2. Describe what changed and why, and how you checked it.
3. Be ready for questions and requests for changes. Reviews are about the code, not the person.

By contributing, you agree that your contribution is licensed under the [MIT License](LICENSE).
# Security Policy

## Supported versions

Security fixes are provided for the latest release.

| Version | Supported |
| --- | --- |
| 1.x | yes |
| < 1.0 | no |

## Reporting a vulnerability

Please do not report security problems in a public issue.

Use the private vulnerability reporting of this repository: open the **Security** tab, choose
**Advisories** and click **Report a vulnerability**.

Please include:

- a description of the problem and its impact
- the steps to reproduce it
- the affected version or commit

Do not include real credentials, API keys or recipient email addresses in your report.

You will get a reply as soon as possible.

## Known limitations

The API (`GET /data`) is read-only and has no authentication by design, because it serves public
market data. If you make it reachable from the internet, put a reverse proxy with rate limiting
in front of it.
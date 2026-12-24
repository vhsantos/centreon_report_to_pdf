# Changelog

## 1.6.0 - 2026-12-24

### Breaking
- Python 3.11 or newer is required (pandas 3).
- `Timezone` in `[CENTREON_SERVER]` must be the time zone of the **Centreon server**. It now defines where each report day starts and ends.
- `email_ssl_or_tls = tls` now requires STARTTLS: the email is not sent if the server doesn't offer it. Use `none` for the old "STARTTLS only if offered" behaviour.
- The SMTP server certificate is checked. Set `email_verify_ssl = False` for a self-signed certificate.
- Logging in with user/password uses the Centreon login API (21.10+). The old login with the password in the URL needs `allow_legacy_login = true`.
- `csv_download_filepath` is optional and only receives a copy of the CSV; the report is always built from a private temporary file.

### Fixed
- Days shown as **Undetermined** when the machine running the script and the Centreon server are in different time zones, and around DST changes.
- Works with pandas 3 and current versions of all dependencies (the tool failed on fresh installs).
- Clear errors (exit code 1) instead of tracebacks for:
  - a wrong token or password;
  - unknown or invalid group IDs;
  - a bad or missing configuration file;
  - unexpected CSVs.
- Error messages no longer show the autologin token, passwords or configuration lines.
- Email: a failed login or send is reported and exits 1. Errors after the email was sent are ignored.
- Temporary CSV files are removed on exit, also on SIGTERM.
- The pie chart shows "No data for this period" instead of failing when all values are 0.
- A CSV starting with a UTF-8 byte-order mark is accepted.

### Added
- `pip install centreon_report_to_pdf` now gives a working `centreon_report_to_pdf` command (and `python -m centreon_report_to_pdf`). Running from a clone works as before.
- MIT license.
- Proxy credentials and port are checked, and special characters in the proxy password are supported.
- `-H`/`-S` work without group IDs in the configuration file; `0` means none.
- `--email_to` warns when email is disabled.
- Tests, CI on Python 3.11 and 3.14, Dependabot, and PyPI Trusted Publishing.

### Removed
- Old Eric IDE project file and the empty root `__init__.py`.

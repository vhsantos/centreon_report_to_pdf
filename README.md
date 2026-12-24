# Centreon Report to PDF

**centreon_report_to_pdf** generates PDF reports from the [Centreon](https://www.centreon.com/) dashboard for Host Groups and Service Groups.

It connects to the Centreon server with an autologin link or a username/password, downloads the Host Group/Service Group CSV for a period of time, and builds a PDF with charts, a summary and a details table. Optionally, it adds a cover page and sends the PDF by email.

The autologin link is the recommended way to log in. A username/password uses the Centreon login API (Centreon 21.10 and later); for older versions set `allow_legacy_login = true`, which sends the password in the URL.

# Tutorial
[Eric Coquard](https://www.sugarbug.fr/) wrote a great tutorial (*in French*) about configuring and using centreon_report_to_pdf. Thanks man !!! :-D (The tutorial is no longer online, and it was written for an older version.)

# Installation

**centreon_report_to_pdf** is tested on Debian and Ubuntu, but it should work anywhere with [Python](https://www.python.org/) 3.11 or newer. It runs from any machine that can reach the Centreon web interface (it doesn't need to run on the Centreon server).

## With pip
```
pip install centreon_report_to_pdf
centreon_report_to_pdf -c /path/to/config.ini
```
`python -m centreon_report_to_pdf` works too. Take [config_example.ini](https://github.com/vhsantos/centreon_report_to_pdf/blob/master/centreon_report_to_pdf/config_example.ini) from the repository as a starting point; a relative `email_body_txt_file` is looked up in the current folder, then next to the config file.

## From the repository
* Clone this repository:
```
git clone https://github.com/vhsantos/centreon_report_to_pdf.git
```

* Install the dependencies:
```
cd centreon_report_to_pdf/centreon_report_to_pdf
pip install -r requirements.txt
```

# Usage

You need a ***'config.ini'*** file first. Copy *"config_example.ini"* from the repository and edit it.

Then run (from the repository folder, or `centreon_report_to_pdf` if installed with pip):
```
python3 centreon_report_to_pdf.py
```
to generate the PDF report.

The script exits with code `0` when the report is built (and sent, if email is enabled) and `1` on any error, with the reason on stderr. Invalid command line options exit with code `2`.


# Options

These command line options override the configuration file:
- -c or --config filename
    - Use another configuration file (default: `config.ini`). For example:
    ```
    python3 centreon_report_to_pdf.py -c client1_config.ini
    ```
- -H or --hostgroup NUMBER
    - The Host Group ID. Repeat it to put two or more Host Groups in the report, for example:
    ```
    python3 centreon_report_to_pdf.py -H 2 -H 12 -H 20
    ```
- -S or --servicegroup NUMBER
    - The Service Group ID. Repeat it to put two or more Service Groups in the report, for example:
    ```
    python3 centreon_report_to_pdf.py -S 1 -S 14 -S 15
    ```
    `-H` replaces `hosts_groups` and `-S` replaces `services_groups` from the configuration file; `0` means none.
- -p or --period PERIOD
    - The time period of the report. Valid values are:
        - yesterday
        - this_week
        - last_week
        - this_month
        - last_month
        - this_year
        - last_year
        - custom (needs `--custom_period_start` and `--custom_period_end`, or the same keys in the configuration file)

    ```
    python3 centreon_report_to_pdf.py -p this_week
    python3 centreon_report_to_pdf.py -p this_year
    python3 centreon_report_to_pdf.py -p custom --custom_period_start 2026-03-01 --custom_period_end 2026-04-01
    ```
    Only full days are reported: the end date is not included (the example above covers all of March), and `this_*` periods don't work on their first day (e.g. `this_month` on the 1st).
    Use the `YYYY-MM-DD` format for custom dates, other formats can be ambiguous (`03/04/2026`).

- -o or --pdf_output /path/to/report.pdf
    - The path of the PDF report.
    ```
    python3 centreon_report_to_pdf.py -H 1 -S 14 -S 15 -o /tmp/my_report.pdf
    ```
- --email_to
    - Send the report to these addresses instead of `email_to` (needs `send_pdf_by_email = true`), for example:
    ```
    python3 centreon_report_to_pdf.py --email_to user@gmail.com --email_to boss@office365.com --email_to it@mycompany.com
    ```

# Time zone

Set `Timezone` in the `[CENTREON_SERVER]` section to the time zone of your **Centreon server** (for example `Europe/Paris` or `America/Santiago`), not the one of the machine running the script.

Centreon stores the availability data per day, from midnight to midnight in its own time zone. If the report period doesn't start and end at the server's midnight, Centreon leaves those days out and shows them as **Undetermined**. When this happens, the script prints a warning with the dates Centreon used.

If `Timezone` is not set, UTC is used.

# Connection

- `verify_ssl = True` checks the Centreon server certificate. Only set it to `False` for a self-signed or expired certificate: anyone between you and the server could then read the token or password.
- To go through a proxy, set `proxy_host` and `proxy_port`, plus `proxy_auth = user:password` if the proxy needs a login.

# Host and Service Group IDs

To list the Host and Service Groups, use the [CLAPI](https://docs.centreon.com/docs/api/clapi/) command line on the Centreon server:

- **Host Group IDs**
```
/usr/share/centreon/bin/centreon -u USERNAME -p PASSWORD -o HG -a show
```

- **Service Group IDs**
```
/usr/share/centreon/bin/centreon -u USERNAME -p PASSWORD -o SG -a show
```

# Report layout
- `sort_data_by_name = True` lists hosts and services by name (the order Centreon sends); `False` puts the lowest availability first.
- `column_size_host` and `column_size_service` set the width (in mm) of the host and service columns. Use `auto` to size them automatically, or a number for long names without spaces (`-` or `_`).

# Cover Page
You can add a cover page with a logo and some titles and texts. Check the `[COVER]` section of the configuration file to enable it and see all parameters.


# Send the PDF Report by email
Enable the `[SMTP]` section of the configuration file to send the PDF report by email. You can:
- Use a local SMTP server or an external one (Gmail, Office 365, etc.), with or without authentication.
- Send the PDF report to one or more recipients.
- Use a text file as the email body.

`email_ssl_or_tls` can be `ssl` (TLS from the start, usually port 465), `tls` (STARTTLS is required: the email is not sent if the server doesn't offer it) or `none` (STARTTLS only if offered). The server certificate is checked; set `email_verify_ssl = False` only for self-signed certificates.


# Report Example
[centreon_report.pdf](https://github.com/vhsantos/centreon_report_to_pdf/blob/master/centreon_report.pdf)


# Development
```
pip install -r requirements-dev.txt
ruff check centreon_report_to_pdf tests setup.py
pytest
```
The tests use anonymized Centreon CSV exports from `tests/fixtures`, so no Centreon server is needed.

See [CHANGELOG.md](https://github.com/vhsantos/centreon_report_to_pdf/blob/master/CHANGELOG.md) for the changes in each version.

# License
[MIT](https://github.com/vhsantos/centreon_report_to_pdf/blob/master/LICENSE) © Victor Hugo dos Santos

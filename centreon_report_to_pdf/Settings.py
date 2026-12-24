import argparse
import atexit
import configparser
import csv
import datetime
import os
import re
import requests
import signal
import sys
import tempfile
from datetime import datetime as dt
from dateutil.parser import parse
from urllib.parse import parse_qs, quote, urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import GlobalVars

VALID_PERIODS = ['yesterday', 'this_week', 'last_week', 'this_month',
                 'last_month', 'this_year', 'last_year', 'custom']

# Seconds to wait for the Centreon server
REQUEST_TIMEOUT = 60

# Reused for every CSV so we only log in once
centreon_session = None

# Temporary files to remove at exit or on SIGTERM
temp_files = set()

config_file_path = 'config.ini'


########################################
########################################
# Print an error and stop.
def fail(message):
    """Print an error on stderr and exit with code 1."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


########################################
########################################
# Small config readers that fail with a clear message instead of a traceback.
def get_text(section, option, default=''):
    """Return the option as stripped text, or default when missing or empty."""
    value = config.get(section, option, fallback=None)
    value = '' if value is None else value.strip()
    return value if value != '' else default


def get_bool(section, option, default):
    """Return the option as a boolean, or default when missing or empty."""
    value = get_text(section, option)
    if value == '':
        return default
    if value.lower() not in config.BOOLEAN_STATES:
        fail(f"'{option}' in [{section}] must be true or false, not '{value}'.")
    return config.BOOLEAN_STATES[value.lower()]


def get_int(section, option, default):
    """Return the option as an integer, or default when missing or empty."""
    value = get_text(section, option)
    if value == '':
        return default
    try:
        return int(value)
    except ValueError:
        fail(f"'{option}' in [{section}] must be a number, not '{value}'.")


def unquote_value(value):
    """Remove one pair of matching quotes around the value, keeping quotes inside it."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
        return value[1:-1]
    return value


########################################
########################################
# Get a list of group IDs from the REPORTS_ID section
def get_group_ids_from_config(option, label):
    """Return the group IDs as a list of integers; 0 and empty values mean none."""
    ids = []
    for item in get_text('REPORTS_ID', option).split(','):
        item = item.strip()
        if item == '':
            continue
        try:
            ids.append(int(item))
        except ValueError:
            fail(f"Invalid {label} ID '{item}' in '{option}' [REPORTS_ID]. IDs must be numbers.")
    return [i for i in ids if i != 0]


########################################
########################################
# Get the Period from configuration file.
def get_period_from_config():
    """Get the Period from configuration file."""
    period = get_text('REPORT', 'period')
    if period == '':
        print("INFO: No period in the configuration file. Using yesterday", file=sys.stderr)
        period = "yesterday"
    return period


########################################
########################################
# Get the Server URL from configuration file.
def get_server_url_from_config():
    """Get the Server URL from configuration file."""
    server_url = get_text('CENTREON_SERVER', 'Server_URL')
    if server_url == '':
        fail("Can't find server_url in [CENTREON_SERVER].")
    return server_url


########################################
########################################
# Get SMTP parameters from configuration file.
def get_smtp_parameters_from_config():
    """Get SMTP parameters from configuration file."""

    GlobalVars.email_from = get_text('SMTP', 'email_from')
    if not check_mail_syntax(GlobalVars.email_from):
        fail(f"Invalid or missing email_from in [SMTP]: '{GlobalVars.email_from}'.")

    GlobalVars.email_to = [t.strip() for t in get_text('SMTP', 'email_to').split(',') if t.strip()]
    if not GlobalVars.email_to:
        fail("Missing email_to in [SMTP].")
    for e in GlobalVars.email_to:
        if not check_mail_syntax(e):
            fail(f"Invalid email_to address in [SMTP]: '{e}'.")

    GlobalVars.email_subject = get_text('SMTP', 'email_subject', GlobalVars.email_subject)
    GlobalVars.email_body_txt_file = find_email_body_file(
        get_text('SMTP', 'email_body_txt_file', GlobalVars.email_body_txt_file))
    GlobalVars.email_verify_ssl = get_bool('SMTP', 'email_verify_ssl', True)
    GlobalVars.email_server = get_text('SMTP', 'email_server', GlobalVars.email_server)

    # Typos or an empty value must not silently turn encryption off
    mode = (config.get('SMTP', 'email_ssl_or_tls', fallback=GlobalVars.email_ssl_or_tls) or '').strip().lower()
    if mode not in ('ssl', 'tls', 'none'):
        fail(f"Invalid email_ssl_or_tls '{mode}' in [SMTP]. Use ssl, tls or none.")
    GlobalVars.email_ssl_or_tls = mode

    GlobalVars.email_port = get_int('SMTP', 'email_port', GlobalVars.email_port)
    GlobalVars.email_authentication = get_bool('SMTP', 'email_authentication', GlobalVars.email_authentication)

    if GlobalVars.email_authentication is True:
        GlobalVars.email_username = get_text('SMTP', 'email_username')
        GlobalVars.email_password = get_text('SMTP', 'email_password')
        if not GlobalVars.email_username or not GlobalVars.email_password:
            fail("email_authentication is on, but email_username or email_password is missing in [SMTP].")


########################################
########################################
# Get Cover Page parameters from configuration file.
def get_cover_parameters_from_config():
    """Get Cover Page parameters from configuration file."""

    logo_file = get_text('COVER', 'cover_logo_file')
    if logo_file:
        if os.path.isfile(logo_file):
            GlobalVars.cover_logo_file = logo_file
        else:
            print(f"WARNING: Cover logo '{logo_file}' not found, the cover has no logo.", file=sys.stderr)

    # The logo frame is 100x50 mm, bigger values are ignored
    logo_size_x = get_int('COVER', 'cover_logo_size_x', GlobalVars.cover_logo_size_x)
    logo_size_y = get_int('COVER', 'cover_logo_size_y', GlobalVars.cover_logo_size_y)
    if logo_size_x <= 100 and logo_size_y <= 50:
        GlobalVars.cover_logo_size_x = logo_size_x
        GlobalVars.cover_logo_size_y = logo_size_y
    else:
        print("WARNING: The cover logo size can't be more than 100x50, using the default size.", file=sys.stderr)

    # An empty text line is allowed, so only a missing option uses the default
    GlobalVars.cover_title_1 = (config.get('COVER', 'cover_title_1', fallback=GlobalVars.cover_title_1) or '').strip()
    GlobalVars.cover_title_2 = (config.get('COVER', 'cover_title_2', fallback=GlobalVars.cover_title_2) or '').strip()
    GlobalVars.cover_text_1 = (config.get('COVER', 'cover_text_1', fallback=GlobalVars.cover_text_1) or '').strip()
    GlobalVars.cover_text_2 = (config.get('COVER', 'cover_text_2', fallback=GlobalVars.cover_text_2) or '').strip()
    GlobalVars.cover_extra_info = get_bool('COVER', 'cover_extra_info', GlobalVars.cover_extra_info)
    GlobalVars.cover_date_format = get_text('COVER', 'cover_date_format', GlobalVars.cover_date_format)


########################################
########################################
# Make sure the folder of the PDF file exists.
def prepare_pdf_output_file(pdf_output_file_path):
    """Create the folder of the PDF file if needed and return the path."""
    directory = os.path.dirname(pdf_output_file_path)

    if directory != "":
        if not os.path.exists(directory):
            try:
                os.makedirs(directory)
            except OSError as e:
                fail(f"Can't create directory {directory}: {e}")
        elif not os.path.isdir(directory):
            fail(f"The PDF folder {directory} is a file.")

    return pdf_output_file_path


########################################
########################################
# Simples function for validating an Email address
def check_mail_syntax(email):
    """Simples function for validating an Email address"""
    # Simple check: allows + tags and long TLDs like .info or .company
    regex = r'^[\w+-]+(\.[\w+-]+)*@([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}$'
    return re.search(regex, email) is not None


########################################
########################################
# Find the email body file: as given, next to the config file, or next to this script.
def find_email_body_file(body_file):
    """Return the path of the email body file, or exit if it doesn't exist."""
    candidates = [body_file]
    if not os.path.isabs(body_file):
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(config_file_path)), body_file))
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), body_file))

    for path in candidates:
        if os.path.isfile(path):
            return path

    print(f"ERROR: Email body file '{body_file}' not found (email_body_txt_file in [SMTP]).", file=sys.stderr)
    sys.exit(1)


########################################
########################################
# Get the csv_download_filepath from configuration file.
def remove_temp_files():
    """Remove the temporary CSV files that are still on disk."""
    for path in list(temp_files):
        if os.path.exists(path):
            os.remove(path)
        temp_files.discard(path)


# atexit doesn't run on SIGTERM: clean up, then die from the signal so no except can swallow it
def on_sigterm(signum, frame):
    remove_temp_files()
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


def get_csv_download_path_from_config():
    """Return a private temporary CSV file to process; a configured path only gets a copy."""
    atexit.register(remove_temp_files)
    signal.signal(signal.SIGTERM, on_sigterm)

    # Overlapping runs could replace a shared file before it's read, so it's never the one processed
    GlobalVars.csv_keep_filepath = config.get('REPORT', 'csv_download_filepath', fallback='') or None

    # A fixed name in /tmp could be read or replaced by other users
    fd, csv_path = tempfile.mkstemp(prefix='centreon_', suffix='.csv')
    os.close(fd)
    temp_files.add(csv_path)
    return csv_path


########################################
########################################
# Get the Centreon server timezone from configuration file.
def get_server_timezone():
    """Get the Centreon server timezone from configuration file."""
    # A bare 'Timezone' line gives None (allow_no_value)
    tz_name = (config.get('CENTREON_SERVER', 'Timezone', fallback='') or '').strip()

    if tz_name == '':
        print("WARNING: 'Timezone' is not set in [CENTREON_SERVER], using UTC. "
              "If the Centreon server uses another timezone, days will show as Undetermined.",
              file=sys.stderr)
        tz_name = 'UTC'

    # Old configs use "utc", but zone names are case sensitive
    if tz_name.upper() == 'UTC':
        tz_name = 'UTC'

    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        print(f"ERROR: Invalid Timezone '{tz_name}'. Use a name like 'Europe/Paris' or 'America/Santiago'.",
              file=sys.stderr)
        sys.exit(1)


########################################
########################################
# Function to get the period from configuration file and convert dates to timestamps.
def convert_periodo_to_timestamp():
    """Return the report period as (start, end) timestamps at midnight in the server timezone."""
    server_timezone = get_server_timezone()
    period = GlobalVars.period

    # Centreon stores one row per day from midnight to midnight in its own timezone,
    # so the dates must be worked out in that timezone too
    today = dt.now(server_timezone).date()

    if period == "yesterday":
        start_date = today - datetime.timedelta(days=1)
        end_date = today

    elif period == "this_week":
        start_date = today - datetime.timedelta(days=today.weekday())
        end_date = today

    elif period == "last_week":
        end_date = today - datetime.timedelta(days=today.weekday())
        start_date = end_date - datetime.timedelta(weeks=1)

    elif period == "this_month":
        start_date = today.replace(day=1)
        end_date = today

    elif period == "last_month":
        end_date = today.replace(day=1)
        start_date = (end_date - datetime.timedelta(days=1)).replace(day=1)

    elif period == "this_year":
        start_date = today.replace(month=1, day=1)
        end_date = today

    elif period == "last_year":
        end_date = today.replace(month=1, day=1)
        start_date = end_date.replace(year=end_date.year - 1)

    elif period == "custom":
        # The time of day is ignored: the end date itself is not included
        start_date = GlobalVars.custom_period_start.date()
        end_date = GlobalVars.custom_period_end.date()

    else:
        print(f"ERROR: Invalid period '{period}'. Valid values: {', '.join(VALID_PERIODS)}",
              file=sys.stderr)
        sys.exit(1)

    if start_date >= end_date:
        print(f"ERROR: The period '{period}' is empty ({start_date} to {end_date}). "
              "Only full days can be reported, so 'this_*' periods don't work on their first day.",
              file=sys.stderr)
        sys.exit(1)

    # Building the datetime with tzinfo picks the right offset for that day, DST included
    def midnight_timestamp(day):
        return int(dt(day.year, day.month, day.day, tzinfo=server_timezone).timestamp())

    start_ts, end_ts = midnight_timestamp(start_date), midnight_timestamp(end_date)

    # A zone can skip a whole day (Pacific/Apia, 2011-12-30), so check the timestamps too
    if start_ts >= end_ts:
        print(f"ERROR: The period '{period}' is empty in the server timezone ({start_date} to {end_date}).",
              file=sys.stderr)
        sys.exit(1)

    # Local times Centreon should echo back in the CSV (01:00 when DST skips midnight)
    GlobalVars.requested_period = [dt.fromtimestamp(ts, server_timezone).replace(tzinfo=None)
                                   for ts in (start_ts, end_ts)]

    return (start_ts, end_ts)


########################################
########################################
# Generate the URL to download based on the configuration file
def prepare_csv_url():
    """Generate the URL to download based on the configuration file"""
    # examples of URLs of download CSV
    # https://SERVER_URL/include/reporting/dashboard/csvExport/csv_HostLogs.php?host=55&start=1580785200&end=1583377200
    # https://SERVER_URL/include/reporting/dashboard/csvExport/csv_HostGroupLogs.php?hostgroup=11&start=1583377200&end=1583463600
    # https://SERVER_URL/include/reporting/dashboard/csvExport/csv_ServiceGroupLogs.php?servicegroup=13&start=1583377200&end=1583463600

    # Get server_url from globalvars
    server_url = GlobalVars.server_url

    # Get the start and end period values.
    (Period_Start,  Periodo_End) = convert_periodo_to_timestamp()

    URLs = []

    # Make URL to Host Groups IDs
    for h in GlobalVars.hosts_groups:
        # Not if it is empty
        if h != 0:
            URLs.append(server_url + "/include/reporting/dashboard/csvExport/csv_HostGroupLogs.php?hostgroup=" +
                        str(h) + "&start=" + str(Period_Start) + "&end=" + str(Periodo_End))

    # Make URL to Services Groups IDs
    for s in GlobalVars.services_groups:
        # Not if it is empty
        if s != 0:
            URLs.append(server_url + "/include/reporting/dashboard/csvExport/csv_ServiceGroupLogs.php?servicegroup=" +
                        str(s) + "&start=" + str(Period_Start) + "&end=" + str(Periodo_End))

    return URLs


########################################
########################################
# Log in to Centreon with the autologin URL, or with user and password.
def login_to_centreon(session):
    """Log in to Centreon so the session gets its cookie."""
    autologin_url = config.get('CENTREON_SERVER', 'AutoLogin_URL', fallback='')
    if autologin_url:
        session.get(autologin_url, timeout=REQUEST_TIMEOUT).raise_for_status()
        return

    server = (config.get('CENTREON_SERVER', 'Server_URL', fallback='') or '').rstrip('/')
    user = config.get('CENTREON_SERVER', 'User', fallback='')
    passwd = config.get('CENTREON_SERVER', 'Password', fallback='')
    if not (server and user and passwd):
        print("ERROR: Set 'autologin_url', or 'server_url', 'user' and 'password' in [CENTREON_SERVER].",
              file=sys.stderr)
        sys.exit(1)

    # Same login call as the Centreon web page (21.10 and later)
    response = session.post(server + '/authentication/providers/configurations/local',
                            json={'login': user, 'password': passwd}, timeout=REQUEST_TIMEOUT)

    try:
        payload = response.json()
    except ValueError:
        payload = None

    # A successful login answers JSON with redirect_uri; a 200 HTML page is not a login
    if response.status_code == 200 and isinstance(payload, dict) and 'redirect_uri' in payload:
        return

    # Only a missing API (404, or the 200 HTML fallback page) means an old Centreon;
    # other errors stop here so the password is not resent in a URL
    if response.status_code == 404 or (response.status_code == 200 and payload is None):
        # The old GET login puts the password in the URL (and in access logs), so it's opt-in
        if not get_bool('CENTREON_SERVER', 'allow_legacy_login', False):
            print("ERROR: The Centreon login API was not found. Use 'autologin_url', or set "
                  "'allow_legacy_login = true' for Centreon older than 21.10 (sends the password in the URL).",
                  file=sys.stderr)
            sys.exit(1)
        session.get(server + '/index.php', timeout=REQUEST_TIMEOUT,
                    params={'useralias': user, 'password': passwd, 'submitLogin': 'Connect'}).raise_for_status()
    else:
        print(f"ERROR: Centreon login failed for user '{user}' (HTTP {response.status_code}).", file=sys.stderr)
        sys.exit(1)


########################################
########################################
# Create the Centreon session on first use and log in.
def get_centreon_session():
    """Return a logged-in session, creating it on the first call."""
    global centreon_session
    if centreon_session is not None:
        return centreon_session

    session = requests.Session()

    # Proxy settings (optional); older examples wrapped the values in quotes
    proxy_host = unquote_value(get_text('CENTREON_SERVER', 'proxy_host'))
    proxy_port = unquote_value(get_text('CENTREON_SERVER', 'proxy_port'))
    proxy_auth = unquote_value(get_text('CENTREON_SERVER', 'proxy_auth'))

    if proxy_host and proxy_port:
        if not proxy_port.isdigit():
            fail(f"proxy_port in [CENTREON_SERVER] must be a number, not '{proxy_port}'.")
        credentials = ''
        if proxy_auth not in ('', ':'):
            proxy_user, _, proxy_pass = proxy_auth.partition(':')
            credentials = f"{quote(proxy_user, safe='')}:{quote(proxy_pass, safe='')}@"
        # Most proxies take plain http even for https traffic (CONNECT), so that's the default scheme
        scheme, _, host = proxy_host.rpartition('://')
        proxy_url = f"{scheme or 'http'}://{credentials}{host}:{proxy_port}"
        session.proxies.update({'http': proxy_url, 'https': proxy_url})

    # Check if user have been disabled the SSL verification. Bad idea, but necesary to work with autosign/expired certificates
    session.verify = get_bool('CENTREON_SERVER', 'verify_ssl', True)

    login_to_centreon(session)
    centreon_session = session
    return centreon_session


########################################
########################################
def download_csv(url_csv):
    global centreon_session
    # Only a session reused from an earlier download can have expired
    had_session = centreon_session is not None
    for attempt in (1, 2):
        try:
            csv_download = get_centreon_session().get(url_csv, timeout=REQUEST_TIMEOUT)
        except requests.RequestException as e:
            # The exception text holds the full URL, which can carry the token or password
            detail = f"HTTP {e.response.status_code}" if e.response is not None else type(e).__name__
            # hostname, not netloc: netloc keeps any user:password@ from the URL
            print(f"ERROR: Request to the Centreon server {urlparse(url_csv).hostname} failed: {detail}",
                  file=sys.stderr)
            sys.exit(1)

        # The reused session may have expired: log in again once
        if attempt == 1 and had_session and 'Bad Session' in csv_download.text:
            centreon_session = None
            continue
        break

    # Name the group in errors, without the URL (it can carry the token)
    query = parse_qs(urlparse(url_csv).query)
    group = ('Host Group ' + query['hostgroup'][0]) if 'hostgroup' in query \
        else ('Service Group ' + query.get('servicegroup', ['?'])[0])

    if csv_download.status_code != 200:
        fail(f"Centreon answered HTTP {csv_download.status_code} for {group}.")

    # Decode the bytes ourselves: Centreon sends no charset, and utf-8-sig drops a BOM like pandas does
    lines = csv_download.content.decode('utf-8-sig', errors='replace').splitlines()
    if lines and lines[0].strip() == 'Bad Session':
        fail("Can't authenticate on the Centreon server (check the autologin token or user/password).")

    # A real export starts with the report type, then the group name on line 2 (csv handles any quoting)
    first_fields = [(row[0].strip() if row else '') for row in csv.reader(lines[:2], delimiter=';')]
    if len(first_fields) < 2 or first_fields[0] not in ('Hostgroup', 'ServiceGroup'):
        fail(f"Centreon didn't send a report CSV for {group} (got: {lines[0][:60] if lines else 'empty answer'!r}).")
    if first_fields[1] == 'undefined':
        fail(f"{group} not found on the Centreon server.")

    # Our own mkstemp file, so it can be written directly
    with open(GlobalVars.csv_download_filepath, 'wb') as csv_file:
        csv_file.write(csv_download.content)

    if GlobalVars.csv_keep_filepath:
        keep_csv_copy(GlobalVars.csv_keep_filepath, csv_download.content)



########################################
########################################
# Save a copy of the CSV at the configured path.
def keep_csv_copy(csv_path, content):
    """Write content to csv_path through a private file renamed into place."""
    # A symlink, hard link or FIFO planted at the path (e.g. in /tmp) is replaced, never followed or truncated
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(csv_path)), suffix='.csv')
        temp_files.add(tmp_path)
        with os.fdopen(fd, 'wb') as csv_file:
            csv_file.write(content)
        os.replace(tmp_path, csv_path)
        temp_files.discard(tmp_path)
        tmp_path = None
    except OSError as e:
        print(f"ERROR: Can't write the CSV file {csv_path}: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
            temp_files.discard(tmp_path)


# Create a list of arguments to command line.


def get_command_line_args():
    """Create a list of arguments to command line."""
    parser = argparse.ArgumentParser()
    parser.add_argument('-c', '--config', action='store',  dest='config_file',
                        default='config.ini',  help='Configuration file (default = config.ini)')
    parser.add_argument('-o', '--pdf_output', action='store',  dest='pdf_output_file',
                        help='PDF file path (default = centreon_report.pdf)')
    parser.add_argument('-p', '--period', action='store', dest='period', choices=VALID_PERIODS,
                        help='Time Period (default = yesterday)')
    parser.add_argument('--custom_period_start', action='store',
                        dest='custom_period_start',   help='Custom time period start')
    parser.add_argument('--custom_period_end', action='store',
                        dest='custom_period_end',   help='Custom time period end')
    parser.add_argument('-H', '--hostgroup', action='append', dest='HG_ID',  default=[],
                        type=int,   help='Hosts Groups IDs (can be used multiples times)')
    parser.add_argument('-S', '--servicegroup', action='append', dest='SG_ID',
                        default=[], type=int, help='Services Groups IDs (can be used multiples times)')
    parser.add_argument('--email_to', action='append', dest='email_to',
                        help='Sent the PDF to an email address (can be used multiples times)')

    args = parser.parse_args()

    # Change the configuration file by default if it was set on command line.
    # Default is: config.ini
    global config, config_file_path
    config = configparser.ConfigParser(allow_no_value=True, interpolation=None)
    config_file_path = args.config_file
    if not os.path.isfile(config_file_path):
        fail(f"Configuration file '{config_file_path}' not found (use -c to choose another one).")
    try:
        with open(config_file_path, encoding='utf-8') as config_file:
            config.read_file(config_file)
    except (OSError, UnicodeDecodeError, configparser.Error) as e:
        # Only the error type and line: the parser message can quote a line holding the token
        line = getattr(e, 'lineno', None)
        fail(f"Can't read the configuration file '{config_file_path}': {type(e).__name__}"
             + (f" at line {line}" if line else "") + ".")

    # Set some global variables from configuration file to GlobalVars.
    GlobalVars.server_url = get_server_url_from_config()
    GlobalVars.csv_download_filepath = get_csv_download_path_from_config()

    # Group IDs: the command line replaces the matching config option
    # 0 means none, on the command line as in the config
    GlobalVars.hosts_groups = [i for i in args.HG_ID if i != 0] if args.HG_ID \
        else get_group_ids_from_config('hosts_groups', 'Host Group')
    GlobalVars.services_groups = [i for i in args.SG_ID if i != 0] if args.SG_ID \
        else get_group_ids_from_config('services_groups', 'Service Group')
    if not GlobalVars.hosts_groups and not GlobalVars.services_groups:
        fail("No Host Group or Service Group IDs: set hosts_groups/services_groups in [REPORTS_ID] or use -H/-S.")

    # PDF output filename path
    GlobalVars.pdf_output_file = prepare_pdf_output_file(
        args.pdf_output_file or get_text('REPORT', 'pdf_output_file', GlobalVars.pdf_output_file))

    # Period
    default_period = get_period_from_config()
    args_period = args.period
    GlobalVars.period = args_period if args_period else default_period

    if GlobalVars.period not in VALID_PERIODS:
        fail(f"Invalid period '{GlobalVars.period}'. Valid values: {', '.join(VALID_PERIODS)}")

    # Custom period: command line wins over the configuration file
    if GlobalVars.period == "custom":
        start_text = args.custom_period_start or get_text('REPORT', 'custom_period_start')
        end_text = args.custom_period_end or get_text('REPORT', 'custom_period_end')

        if not start_text or not end_text:
            fail("The 'custom' period needs a start and an end date "
                 "(custom_period_start/custom_period_end or --custom_period_start/--custom_period_end).")

        try:
            GlobalVars.custom_period_start = parse(start_text)
            GlobalVars.custom_period_end = parse(end_text)
        except (ValueError, OverflowError):
            fail(f"Invalid custom period dates: '{start_text}' / '{end_text}'. Use YYYY-MM-DD.")

    # Email configuration
    GlobalVars.send_pdf_by_email = get_bool('SMTP', 'send_pdf_by_email', False)
    if args.email_to and GlobalVars.send_pdf_by_email is False:
        print("WARNING: --email_to is ignored because send_pdf_by_email is false in [SMTP].", file=sys.stderr)
    if GlobalVars.send_pdf_by_email is True:
        get_smtp_parameters_from_config()

        if args.email_to:
            for e in args.email_to:
                if not check_mail_syntax(e):
                    fail(f"Invalid --email_to address: '{e}'.")
            GlobalVars.email_to = args.email_to

    # Cover Page Configuration
    GlobalVars.include_cover_page = get_bool('COVER', 'include_cover_page', False)
    if GlobalVars.include_cover_page is True:
        get_cover_parameters_from_config()

    # Sort CSV data by host/service name or by downtime %
    GlobalVars.sort_data_by_name = get_bool('REPORT', 'sort_data_by_name', GlobalVars.sort_data_by_name)

    # Column sizes: a number, or auto
    for option in ('column_size_host', 'column_size_service'):
        value = get_text('REPORT', option, 'auto')
        setattr(GlobalVars, option, 'auto' if value.lower() == 'auto' else get_int('REPORT', option, 'auto'))

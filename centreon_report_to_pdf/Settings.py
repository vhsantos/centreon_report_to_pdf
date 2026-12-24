import argparse
import atexit
import configparser
import datetime
import os
import re
import requests
import signal
import sys
import tempfile
from datetime import datetime as dt
from dateutil.parser import parse
from urllib.parse import urlparse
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
# Get the HostGroup IDs from ID section
def get_HG_IDs_from_config():
    """Get the HostGroup ID wiht space and convert it to a list"""
    # check if all HG_IDs are integers.
    try:
        hg_list = config.get('REPORTS_ID', 'Hosts_Groups').replace(
            ' ', '').split(',')
        # Check if values are only integers
        try:
            hg_list = [int(x) for x in hg_list]
        except:
            return [0]
    except:
        print("Can't get the Host Groups IDs from the configuration file.")
        sys.exit()

    return hg_list


########################################
########################################
# Get the HostGroup IDs from ID section
def get_SG_IDs_from_config():
    """Get the HostGroup ID wiht space and convert it to a list"""
    # check if all HG_IDs are integers.
    try:
        hg_list = config.get('REPORTS_ID', 'services_groups').replace(
            ' ', '').split(',')
        # Check if values are only integers
        try:
            hg_list = [int(x) for x in hg_list]
        except:
            return [0]
    except:
        print("Can't get the Services Groups IDs from the configuration file.")
        sys.exit()

    return hg_list


########################################
########################################
# Get the Period from configuration file.
def get_period_from_config():
    """Get the Period from configuration file."""
    # Check if period is defined on configuration file.
    try:
        period = config.get('REPORT', 'period')
    except:
        print("INFO: Can't determinte the period. Using yesterday")
        period = "yesterday"
        pass

    return period


########################################
########################################
# Get the Server URL from configuration file.
def get_server_url_from_config():
    """Get the Server URL from configuration file."""
    try:
        # Get the server url from configuration file.
        server_url = config.get('CENTREON_SERVER', 'Server_URL')

    except configparser.NoOptionError:
        print("ERROR: Can't find server_url on configuration file.")
        sys.exit()

    return server_url


########################################
########################################
# Get SMTP parameters from configuration file.
def get_smtp_parameters_from_config():
    """Get SMTP parameters from configuration file."""

    # Get from
    try:
        GlobalVars.email_from = config.get('SMTP', 'email_from')

        # strip any space at the begin or end
        GlobalVars.email_from = str(GlobalVars.email_from.strip())

        if check_mail_syntax(GlobalVars.email_from) is False:
            sys.exit()

    except:
        print("ERROR: Can't get the email From or it is invalid.")
        sys.exit()

    # Get To
    try:
        GlobalVars.email_to = config.get('SMTP', 'email_to').split(',')

        # strip any space at the begin or end
        GlobalVars.email_to = [str(t).strip() for t in GlobalVars.email_to]

        for e in GlobalVars.email_to:
            if check_mail_syntax(e) is False:
                sys.exit()

    except:
        print("ERROR: Can't get the email To or it is invalid.")
        sys.exit()

    # Get some default values
    try:
        GlobalVars.email_subject = config.get('SMTP', 'email_subject')
    except:
        pass

    GlobalVars.email_body_txt_file = find_email_body_file(
        config.get('SMTP', 'email_body_txt_file', fallback='') or GlobalVars.email_body_txt_file)

    GlobalVars.email_verify_ssl = config.getboolean('SMTP', 'email_verify_ssl', fallback=True)

    try:
        GlobalVars.email_server = config.get('SMTP', 'email_server')
    except:
        pass

    # Typos or an empty value must not silently turn encryption off
    mode = (config.get('SMTP', 'email_ssl_or_tls', fallback=GlobalVars.email_ssl_or_tls) or '').strip().lower()
    if mode not in ('ssl', 'tls', 'none'):
        print(f"ERROR: Invalid email_ssl_or_tls '{mode}' in [SMTP]. Use ssl, tls or none.", file=sys.stderr)
        sys.exit(1)
    GlobalVars.email_ssl_or_tls = mode

    try:
        GlobalVars.email_port = config.getint('SMTP', 'email_port')
    except:
        pass

    try:
        GlobalVars.email_authentication = config.getboolean(
            'SMTP', 'email_authentication')
    except:
        pass

    # Check by username and password if authentication is enable
    if GlobalVars.email_authentication is True:
        try:
            GlobalVars.email_username = config.get('SMTP', 'email_username')
            GlobalVars.email_password = config.get('SMTP', 'email_password')

            # check if username or password are not configured.
            if GlobalVars.email_username is None or GlobalVars.email_password is None or len(GlobalVars.email_username) == 0 or len(GlobalVars.email_password) == 0:
                sys.exit()

        except:
            print(
                "ERROR: Can't get username or password to authentication on configuration file.")
            sys.exit()


########################################
########################################
# Get Cover Page parameters from configuration file.
def get_cover_parameters_from_config():
    """Get Cover Page parameters from configuration file."""

    # get the path to logo file.
    try:
        logo_file = config.get('COVER', 'cover_logo_file')

        # Check if the logo file exists.
        if os.path.exists(logo_file):
            GlobalVars.cover_logo_file = config.get('COVER', 'cover_logo_file')

    except:
        pass

    # get the size
    try:
        logo_size_x = config.getint('COVER', 'cover_logo_size_x')
        logo_size_y = config.getint('COVER', 'cover_logo_size_y')

        # Check the logo size is valid
        if logo_size_x <= 100:
            GlobalVars.cover_logo_size_x = config.getint(
                'COVER', 'cover_logo_size_x')
        if logo_size_y <= 50:
            GlobalVars.cover_logo_size_y = config.getint(
                'COVER', 'cover_logo_size_y')
    except:
        pass

    # get the lines texts to title and text
    try:
        GlobalVars.cover_title_1 = config.get('COVER', 'cover_title_1')
    except:
        pass

    try:
        GlobalVars.cover_title_2 = config.get('COVER', 'cover_title_2')
    except:
        pass

    try:
        GlobalVars.cover_text_1 = config.get('COVER', 'cover_text_1')
    except:
        pass

    try:
        GlobalVars.cover_text_2 = config.get('COVER', 'cover_text_2')
    except:
        pass

    # Check if we need to add the date and server URL
    try:
        GlobalVars.cover_extra_info = config.getboolean(
            'COVER', 'cover_extra_info')
    except:
        pass

    try:
        GlobalVars.cover_date_format = config.get('COVER', 'cover_date_format')
    except:
        pass


########################################
########################################
# Get the pdf_output_file from configuration file.
def get_pdf_output_file_from_config():
    """Get the pdf_output_file from configuration file."""

    # check if pdf_output_file exists configuration file.
    try:
        pdf_output_file_path = config.get('REPORT', 'pdf_output_file')
        # Get the directory path
        directory = os.path.dirname(pdf_output_file_path)

        if directory != "":
            # check if path directory exist, if not, create it.
            if not os.path.exists(directory):
                try:
                    os.makedirs(directory)
                except:
                    print("Can't create directory: " + directory)
                    sys.exit()
            # If exist, check if it is a directory.
            else:
                if os.path.isdir(directory) is not True:
                    print("Directory path is a file.")
                    sys.exit()

    except:
        print("Can't get the PDF_Output_File from the configuration file.")
        sys.exit()

    return pdf_output_file_path


########################################
########################################
# Simples function for validating an Email address
def check_mail_syntax(email):
    """Simples function for validating an Email address"""

    # Make a regular expression  for validating an Email
    regex = r'^\w+([\.-]?\w+)*@\w+([\.-]?\w+)*(\.\w{2,3})+$'

    # pass the regualar expression and the string in search() method
    if (re.search(regex, email)):
        return True
    else:
        return False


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
        if not config.getboolean('CENTREON_SERVER', 'allow_legacy_login', fallback=False):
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

    # Check for proxy settings on the configuration file (optional)
    try:
        proxy_host = config.get('CENTREON_SERVER', 'proxy_host')
        proxy_port = config.get('CENTREON_SERVER', 'proxy_port')
        proxy_auth = config.get('CENTREON_SERVER', 'proxy_auth', fallback=':')

        # Proxy setup
        if proxy_host != "" and proxy_port != "":
            proxies = {
                "https": "https://{}@{}:{}/".format(proxy_auth, proxy_host, proxy_port),
                "http": "http://{}@{}:{}/".format(proxy_auth, proxy_host, proxy_port)
            }
            # Update session with proxy parameters
            session.proxies.update(proxies)
    except:
        pass

    # Check if user have been disabled the SSL verification. Bad idea, but necesary to work with autosign/expired certificates
    session.verify = config.getboolean('CENTREON_SERVER', 'verify_ssl', fallback=True)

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

    # Check if download was OK (200)
    if 'undefined' in (csv_download.text):
        print('ERROR: Host Group o Service Group ID not found on Centreon server.', file=sys.stderr)
        sys.exit(1)
    elif csv_download.status_code == 200 and 'Bad Session' not in (csv_download.text):
        # Our own mkstemp file, so it can be written directly
        with open(GlobalVars.csv_download_filepath, 'wb') as csv_file:
            csv_file.write(csv_download.content)

        if GlobalVars.csv_keep_filepath:
            keep_csv_copy(GlobalVars.csv_keep_filepath, csv_download.content)

    else:
        print("ERROR: Can't authenticate on centreon server.", file=sys.stderr)
        sys.exit(1)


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
    config.read(config_file_path)

    # Set some global variables from configuration file to GlobalVars.
    GlobalVars.server_url = get_server_url_from_config()
    GlobalVars.csv_download_filepath = get_csv_download_path_from_config()

    # Get the default values from configuration files and check if is necesary to overight it by command line arguments
    # Host_Groups IDs
    default_HGs = get_HG_IDs_from_config()
    args_HGs = args.HG_ID
    GlobalVars.hosts_groups = args_HGs if args_HGs else default_HGs

    # Services_Groups IDs
    default_SGs = get_SG_IDs_from_config()
    args_SGs = args.SG_ID
    GlobalVars.services_groups = args_SGs if args_SGs else default_SGs

    # PDF output filename path
    default_pdf_output_file = get_pdf_output_file_from_config()
    args_pdf_output_file = args.pdf_output_file
    GlobalVars.pdf_output_file = args_pdf_output_file if args_pdf_output_file else default_pdf_output_file

    # Period
    default_period = get_period_from_config()
    args_period = args.period
    GlobalVars.period = args_period if args_period else default_period

    if GlobalVars.period not in VALID_PERIODS:
        print(f"ERROR: Invalid period '{GlobalVars.period}'. Valid values: {', '.join(VALID_PERIODS)}",
              file=sys.stderr)
        sys.exit(1)

    # Custom period: command line wins over the configuration file
    if GlobalVars.period == "custom":
        start_text = args.custom_period_start or config.get(
            'REPORT', 'custom_period_start', fallback=None)
        end_text = args.custom_period_end or config.get(
            'REPORT', 'custom_period_end', fallback=None)

        if not start_text or not end_text:
            print("ERROR: The 'custom' period needs a start and an end date "
                  "(custom_period_start/custom_period_end or --custom_period_start/--custom_period_end).",
                  file=sys.stderr)
            sys.exit(1)

        try:
            GlobalVars.custom_period_start = parse(start_text)
            GlobalVars.custom_period_end = parse(end_text)
        except (ValueError, OverflowError):
            print(f"ERROR: Invalid custom period dates: '{start_text}' / '{end_text}'. Use YYYY-MM-DD.",
                  file=sys.stderr)
            sys.exit(1)

    # Email configuration
    try:
        GlobalVars.send_pdf_by_email = config.getboolean(
            'SMTP', 'send_pdf_by_email')

        # Check if send pdf by email are enable configuration file.
        if GlobalVars.send_pdf_by_email is True:
            # If enable
            # Get all SMTP parameters from configuration file.
            get_smtp_parameters_from_config()

            # PDF output filename path
            args_email_to = args.email_to

            # Check if the email address to is OK
            if args_email_to:

                for e in args_email_to:
                    if check_mail_syntax(e) is False:
                        print("ERROR: Invalid email To address.")
                        sys.exit()

            GlobalVars.email_to = args_email_to if args_email_to else GlobalVars.email_to

    # Only config errors here, so exits from the checks above keep their own message
    except (configparser.Error, ValueError):
        print("ERROR: Problem with the SMTP configuration", file=sys.stderr)
        sys.exit(1)

    # Cover Page Configuration
    try:
        GlobalVars.include_cover_page = config.getboolean(
            'COVER', 'include_cover_page')

        # Check if Cover page is enable or not
        if GlobalVars.include_cover_page is True:
            # Get all Cover Page parameters from configuration file.
            get_cover_parameters_from_config()

    except:
        pass

    # Sort CSV data by host/service name or by downtime %
    try:
        GlobalVars.sort_data_by_name = config.getboolean(
            'REPORT', 'sort_data_by_name')
    except:
        pass

    # Get the value of the column size for the host
    try:
        GlobalVars.column_size_host = config.getint(
            'REPORT', 'column_size_host')

    except:
        pass

    # Get the value of the column size for the service
    try:
        GlobalVars.column_size_service = config.getint(
            'REPORT', 'column_size_service')
    except:
        pass

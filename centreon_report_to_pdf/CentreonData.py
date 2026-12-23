import pandas as pd
import sys
import GlobalVars

# Function to get the two first lines from centreon CSV
# data example:
# 1 ServiceGroup;Begin date; End date; Duration
# 2 Service_name;23/02/2020 00:00:00; 01/03/2020 00:00:00; 604800s


def get_centreon_csv_info():
    """Function to get the two first lines from centreon CSV"""

    # Read the CSV File
    # Conserver "begin date" and "end date" to datetime64
    csv_info = pd.read_csv(GlobalVars.csv_download_filepath,
                           sep=";",  nrows=1, parse_dates=[1, 2],  dayfirst=True)

    return csv_info


########################################
########################################
# Function to get the information resumen from centreon CSV between lines 5-11
# The manual head is necesary because a error in the CSV file that add an extra ";" at the end of lines.
# data example:
#  5 Status;Total Time;Mean Time;Alert
#  6 OK;99.94%;99.94%;14;
#  7 Warning;0.01%;0.01%;3;
#  8 Critical;0.05%;0.05%;12;
#  9 Unknown;0%;0%;0;
# 10 Scheduled Downtimes;0%;;;
# 11 Undetermined;0%;;;
def get_centreon_csv_resume():
    """Function to get the information resumen from centreon CSV between lines 5-11"""

    # Define columns to be used
    if GlobalVars.report_type == 'ServiceGroup':
        PD_NROWS = 6
        PD_SKIPROWS = 4
        PD_USECOLS = ["Status", "Total Time",   "Mean Time",  "Alert"]
    elif GlobalVars.report_type == 'Hostgroup':
        PD_NROWS = 5
        PD_SKIPROWS = 3
        PD_USECOLS = ["Status", "Total Time",   "Mean Time",  " Alert"]

    # Read the CSV File
    csv_resume = pd.read_csv(GlobalVars.csv_download_filepath,  sep=";",
                             nrows=PD_NROWS,  skiprows=PD_SKIPROWS,  usecols=PD_USECOLS)

    # Rename columns names that will be in the PDF
    csv_resume.columns = ["Status",  "Total Time",  "Mean Time",  "Alerts"]

    # Strip the "%" but keep strings, so the PDF shows "100" and not "100.0"
    for col_name in ['Total Time', 'Mean Time']:
        csv_resume[col_name] = csv_resume[col_name].str.replace(
            '%', '').str.strip().fillna('0')

    # Downtime/Undetermined rows have no alert count
    csv_resume['Alerts'] = pd.to_numeric(
        csv_resume['Alerts'], errors='coerce').fillna(0).astype(int)

    # Status case differs between CSV types (UP vs Up)
    csv_resume['Status'] = csv_resume['Status'].str.capitalize()

    # Retun the details dataframe
    return csv_resume


########################################
########################################
# Strip "%"/spaces and convert in place: "Alert" columns to int, the others to float
def convert_numeric_columns(df, text_columns):
    """Convert the numeric columns of a details dataframe in place."""
    for col_name in df.columns:
        if col_name in text_columns:
            continue
        cleaned = df[col_name].astype(str).str.replace(
            '%', '').str.replace(' ', '')
        values = pd.to_numeric(cleaned, errors='coerce')
        if col_name.endswith('Alert'):
            df[col_name] = values.fillna(0).astype(int)
        else:
            df[col_name] = values.astype(float)


########################################
########################################
# Function to get the information details from centreon CSV placed after line 15
# Is necesary to force pandas to process the blank line to know where we need to stop
#
# data example of ServiceGroup
# 15 Host;Service;OK %;OK Mean Time %;OK Alert;Warning %;Warning Mean Time %;Warning Alert;Critical %;Critical Mean Time %;Critical Alert;Unknown %;UnknownMean Time %;Unknown Alert;Scheduled Downtimes %;Undetermined
# 16 server-dhcp;Trafico;100%;100%;0;0%;0%;0;0%;0%;0;0%;0%;0;0 %;0%
# 17 server-93;check_hp_hardware;100%;100%;0;0%;0%;0;0%;0%;0;0%;0%;0;0 %;0%
# [...]
# 58 server-4;Load;100%;100%;0;0%;0%;0;0%;0%;0;0%;0%;0;0 %;0%
# 59
# 60
# 61 Day;Duration;OK Mean Time;OK Alert;Warning Mean Time;Warning Alert;Unknown Mean Time;Unknown Alert;Critical Mean     Time;Critical Alert;Day
# 62 1582945200;55450.7462s;99.96%;2;0.02%;1;0%;0;0.02%;1;2020-02-29 00:00:00;
def get_centreon_csv_details_HG():
    """Function to get the information details from centreon CSV placed after line 12"""
    # Define columns to be used
    COLUMN_DATA = ['Hosts', 'Up %', 'Up Alert', 'Down %', 'Down Alert',
                   'Unreachable %', 'Unreachable Alert', 'Scheduled Downtimes %', 'Undetermined %']

    # read the CSV file after line 15 where the headers start
    # Force dtype to "Unknown Alert" - BUG :-(
    csv_details = pd.read_csv(GlobalVars.csv_download_filepath,  sep=";",  skiprows=11,
                              skip_blank_lines=False,  usecols=COLUMN_DATA,  dtype={"Unreachable Alert": 'str'})

    # check by blank lines
    try:
        # get the line number where is the first blank line
        first_row_with_all_NaN = csv_details[csv_details.isnull().all(
            axis=1) == True].index.tolist()[0]
        # if exists a blank line, return all values before the blank line.
        csv_details = csv_details[0:first_row_with_all_NaN]
    except IndexError:
        # if don't exists a blank line, continue
        pass

    convert_numeric_columns(csv_details, ['Hosts'])

    # Rename columns names that will be in the PDF
    csv_details.columns = ['Hosts', 'Up', '', 'Down',
                           '', 'Unreachable', '', 'Scheduled', 'Undetermined']

    # Sort CSV by OK descending (to get focus in the most worse first)
    if GlobalVars.sort_data_by_name is False:
        csv_details = csv_details.sort_values(
            ['Up', 'Hosts'], axis=0, ascending=[True, True])

    # Retun the details dataframe
    return csv_details


########################################
########################################
# Function to get the information details from centreon CSV placed after line 15
# Is necesary to force pandas to process the blank line to know where we need to stop
#
# data example of ServiceGroup
# 15 Host;Service;OK %;OK Mean Time %;OK Alert;Warning %;Warning Mean Time %;Warning Alert;Critical %;Critical Mean Time %;Critical Alert;Unknown %;UnknownMean Time %;Unknown Alert;Scheduled Downtimes %;Undetermined
# 16 server-dhcp;Trafico;100%;100%;0;0%;0%;0;0%;0%;0;0%;0%;0;0 %;0%
# 17 server-93;check_hp_hardware;100%;100%;0;0%;0%;0;0%;0%;0;0%;0%;0;0 %;0%
# [...]
# 58 server-4;Load;100%;100%;0;0%;0%;0;0%;0%;0;0%;0%;0;0 %;0%
# 59
# 60
# 61 Day;Duration;OK Mean Time;OK Alert;Warning Mean Time;Warning Alert;Unknown Mean Time;Unknown Alert;Critical Mean     Time;Critical Alert;Day
# 62 1582945200;55450.7462s;99.96%;2;0.02%;1;0%;0;0.02%;1;2020-02-29 00:00:00;
def get_centreon_csv_details_SG():
    """Function to get the information details from centreon CSV placed after line 15"""
    # Define columns to be used
    COLUMN_DATA = ["Host", "Service", "OK %", "OK Alert", "Warning %", "Warning Alert", "Critical %",
                   "Critical Alert", "Unknown %", "Unknown Alert",  "Scheduled Downtimes %",  "Undetermined"]

    # read the CSV file after line 15 where the headers start
    # Force dtype to "Unknown Alert" - BUG :-(
    csv_details = pd.read_csv(GlobalVars.csv_download_filepath,  sep=";",  skiprows=14,
                              skip_blank_lines=False,  usecols=COLUMN_DATA,  dtype={"Unknown Alert": 'str'})

    # check by blank lines
    try:
        # get the line number where is the first blank line
        first_row_with_all_NaN = csv_details[csv_details.isnull().all(
            axis=1) == True].index.tolist()[0]
        # if exists a blank line, return all values before the blank line.
        csv_details = csv_details[0:first_row_with_all_NaN]
    except IndexError:
        # if don't exists a blank line, continue
        pass

    convert_numeric_columns(csv_details, ['Host', 'Service'])

    # Rename columns names that will be in the PDF
    csv_details.columns = ['Host', 'Service', 'OK', '', 'Warning',
                           '', 'Critical', '', 'Unknown', '', 'Scheduled', 'Undetermined']

    # Sort CSV by OK descending (to get focus in the most worse first)
    if GlobalVars.sort_data_by_name is False:
        csv_details = csv_details.sort_values(
            ["OK", "Host", "Service"], axis=0, ascending=[True, True, True])

    # Retun the details dataframe
    return csv_details


########################################
########################################
# Function to get the type of report (Host|Hostgroup|ServiceGroup)
# and set some variables.
def get_centreon_report_type():
    """Function to get the type of report (Host|Hostgroup|ServiceGroup) and set some variables."""

    # Get the type of report
    data_df = get_centreon_csv_info()

    # Get the content of first field on CSV
    GlobalVars.report_type = data_df.columns[0]

    # Other dates than the ones we asked for mean our window doesn't match Centreon's daily rows
    period_dates = [data_df[col][0] for col in data_df.columns[1:3]]
    expected = GlobalVars.requested_period
    if expected and any(hasattr(d, 'hour') and d != e for d, e in zip(period_dates, expected)):
        print(f"WARNING: Centreon reports the period as {period_dates[0]} - {period_dates[1]}, "
              f"but {expected[0]} - {expected[1]} was requested. "
              "Set 'Timezone' in [CENTREON_SERVER] to the Centreon server timezone, "
              "otherwise days are shown as Undetermined.", file=sys.stderr)

    # Get the report type
    if GlobalVars.report_type == 'ServiceGroup':
        GlobalVars.report_type_name = 'Service Group'
    elif GlobalVars.report_type == 'Hostgroup':
        GlobalVars.report_type_name = 'Host Group'
    else:
        # Only Host Group and Service Group exports are supported (Host reports are not)
        print(f"ERROR: Unsupported report type '{GlobalVars.report_type}' in the Centreon CSV.", file=sys.stderr)
        sys.exit(1)

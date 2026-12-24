import shutil
from datetime import datetime

import pytest
from conftest import FIXTURES

import CentreonData
import GlobalVars


@pytest.fixture
def load_csv(tmp_path, monkeypatch):
    """Point the parser at a fixture CSV, as if Centreon had just sent it."""
    def load(name):
        target = tmp_path / name
        shutil.copy(FIXTURES / name, target)
        monkeypatch.setattr(GlobalVars, 'csv_download_filepath', str(target))
        monkeypatch.setattr(GlobalVars, 'requested_period', None)
        CentreonData.get_centreon_report_type()
    return load


def test_host_group_csv(load_csv):
    load_csv('hostgroup.csv')
    assert GlobalVars.report_type_name == 'Host Group'

    details = CentreonData.get_centreon_csv_details_HG()
    assert len(details) == 14
    host = details[details['Hosts'] == 'host-06'].iloc[0]
    assert (host['Up'], host['Scheduled']) == (99.99, 0.01)

    resume = CentreonData.get_centreon_csv_resume()
    assert float(resume.loc[resume['Status'] == 'Up', 'Total Time'].iloc[0]) == 100


def test_service_group_csv(load_csv):
    load_csv('servicegroup.csv')
    assert GlobalVars.report_type_name == 'Service Group'

    details = CentreonData.get_centreon_csv_details_SG()
    assert len(details) == 93
    assert {'Host', 'Service', 'OK', 'Critical', 'Undetermined'} <= set(details.columns)

    resume = CentreonData.get_centreon_csv_resume().set_index('Status')['Total Time'].astype(float)
    assert (resume['Ok'], resume['Scheduled downtimes']) == (95.08, 4.92)


def test_period_mismatch_warns(load_csv, monkeypatch, capsys):
    # A wrong Timezone makes the requested window start at 01:00, but Centreon's rows start at midnight
    load_csv('hostgroup.csv')
    capsys.readouterr()
    monkeypatch.setattr(GlobalVars, 'requested_period', [datetime(2026, 11, 1, 1), datetime(2026, 12, 1, 1)])
    CentreonData.get_centreon_report_type()
    assert "Set 'Timezone' in [CENTREON_SERVER]" in capsys.readouterr().err

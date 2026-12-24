import shutil
import sys

from conftest import FIXTURES

CONFIG = """
[CENTREON_SERVER]
server_url = https://centreon.example.com/centreon/
autologin_url = https://centreon.example.com/centreon/main.php?autologin=1&useralias=test&token=x
Timezone = America/Punta_Arenas

[REPORT]
pdf_output_file = {pdf}

[REPORTS_ID]
hosts_groups = 11
services_groups = 6

[COVER]
include_cover_page = true
cover_title_1 = Availability Report
"""


def test_builds_pdf_from_fixtures(tmp_path, monkeypatch, capsys):
    """Run the whole report (config, CSV parsing, PDF) on anonymized Centreon exports, no server."""
    import BuildPDF
    import GlobalVars
    import Settings

    config = tmp_path / 'config.ini'
    pdf = tmp_path / 'report.pdf'
    config.write_text(CONFIG.format(pdf=pdf))
    monkeypatch.setattr(sys, 'argv', [
        'centreon_report_to_pdf', '-c', str(config), '-p', 'custom',
        '--custom_period_start', '2026-11-01', '--custom_period_end', '2026-12-01'])

    Settings.get_command_line_args()

    def fake_download(url):
        name = 'hostgroup.csv' if 'hostgroup=' in url else 'servicegroup.csv'
        shutil.copy(FIXTURES / name, GlobalVars.csv_download_filepath)

    monkeypatch.setattr(BuildPDF, 'download_csv', fake_download)
    BuildPDF.build_report()

    # The fixtures cover exactly the requested month in this timezone, so no mismatch warning
    assert 'WARNING' not in capsys.readouterr().err

    data = pdf.read_bytes()
    assert data.startswith(b'%PDF')
    # Cover + one page per group at least
    assert data.count(b'/Type /Page\n') + data.count(b'/Type /Page ') >= 3

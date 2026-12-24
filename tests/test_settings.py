import configparser
import datetime

import pytest

import GlobalVars
import Settings


def use_config(text):
    config = configparser.ConfigParser(allow_no_value=True, interpolation=None)
    config.read_string(text)
    Settings.config = config


def period_at(monkeypatch, now_utc, period, timezone):
    """Return the (start, end) local datetimes for a period, as if run at now_utc."""
    use_config(f"[CENTREON_SERVER]\nTimezone = {timezone}\n")
    GlobalVars.period = period

    class FrozenDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return now_utc.astimezone(tz)

    monkeypatch.setattr(Settings, 'dt', FrozenDatetime)
    start, end = Settings.convert_periodo_to_timestamp()
    tz = Settings.get_server_timezone()
    return [datetime.datetime.fromtimestamp(t, tz).replace(tzinfo=None) for t in (start, end)]


def utc(*args):
    return datetime.datetime(*args, tzinfo=datetime.timezone.utc)


def test_last_month_uses_the_server_date(monkeypatch):
    # 00:30 UTC on Dec 1 is still Nov 30 in Punta Arenas (UTC-3), so last month is October
    start, end = period_at(monkeypatch, utc(2026, 12, 1, 0, 30), 'last_month', 'America/Punta_Arenas')
    assert (start, end) == (datetime.datetime(2026, 10, 1), datetime.datetime(2026, 11, 1))


def test_yesterday_is_midnight_to_midnight(monkeypatch):
    start, end = period_at(monkeypatch, utc(2026, 12, 22, 12), 'yesterday', 'Europe/Paris')
    assert (start, end) == (datetime.datetime(2026, 12, 21), datetime.datetime(2026, 12, 22))


def test_dst_day_skipping_midnight_starts_at_one(monkeypatch):
    # Santiago skips 00:00 on 2026-09-06, so that day really starts at 01:00
    start, _ = period_at(monkeypatch, utc(2026, 9, 7, 12), 'yesterday', 'America/Santiago')
    assert start == datetime.datetime(2026, 9, 6, 1)


def test_this_month_on_its_first_day_is_rejected(monkeypatch, capsys):
    with pytest.raises(SystemExit) as exit_info:
        period_at(monkeypatch, utc(2026, 12, 1, 12), 'this_month', 'UTC')
    assert exit_info.value.code == 1
    assert 'is empty' in capsys.readouterr().err


@pytest.mark.parametrize('email, valid', [
    ('a+tag@example.company', True),
    ('first.last@sub.example.info', True),
    ('.user@example.com', False),
    ('user..name@example.com', False),
    ('user@-example.com', False),
    ('bad@', False),
])
def test_email_check(email, valid):
    assert Settings.check_mail_syntax(email) is valid


@pytest.mark.parametrize('value, expected', [
    ('"10.0.0.1"', '10.0.0.1'),
    ("user:pass'", "user:pass'"),
    ('plain', 'plain'),
])
def test_unquote_value(value, expected):
    assert Settings.unquote_value(value) == expected


def test_group_ids_skip_zero_and_reject_text():
    use_config("[REPORTS_ID]\nhosts_groups = 11, 0, 12\nservices_groups = 3,abc\n")
    assert Settings.get_group_ids_from_config('hosts_groups', 'Host Group') == [11, 12]
    with pytest.raises(SystemExit) as exit_info:
        Settings.get_group_ids_from_config('services_groups', 'Service Group')
    assert exit_info.value.code == 1


def test_invalid_smtp_mode_is_rejected(tmp_path, capsys):
    body = tmp_path / 'body.txt'
    body.write_text('Report attached.')
    use_config("[SMTP]\nemail_from = a@example.com\nemail_to = b@example.com\n"
               f"email_body_txt_file = {body}\nemail_ssl_or_tls = tsl\n")
    with pytest.raises(SystemExit) as exit_info:
        Settings.get_smtp_parameters_from_config()
    assert exit_info.value.code == 1
    assert "Invalid email_ssl_or_tls 'tsl'" in capsys.readouterr().err

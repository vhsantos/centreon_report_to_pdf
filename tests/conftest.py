import sys
from pathlib import Path

import pytest

# The scripts import each other as top-level modules, so put their folder on the path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'centreon_report_to_pdf'))

FIXTURES = Path(__file__).resolve().parent / 'fixtures'


@pytest.fixture(autouse=True)
def restore_global_state():
    """The scripts keep their state in module globals, so put it back after each test."""
    import GlobalVars
    import Settings

    saved_vars = dict(vars(GlobalVars))
    saved_settings = {name: getattr(Settings, name) for name in ('config', 'config_file_path')
                      if hasattr(Settings, name)}
    saved_temp_files = set(Settings.temp_files)
    yield
    for name in list(vars(GlobalVars)):
        if name not in saved_vars:
            delattr(GlobalVars, name)
    vars(GlobalVars).update(saved_vars)
    for name in ('config', 'config_file_path'):
        if name in saved_settings:
            setattr(Settings, name, saved_settings[name])
        elif hasattr(Settings, name):
            delattr(Settings, name)
    # Remove temp files a test created, the atexit hook would only run at the very end
    for path in Settings.temp_files - saved_temp_files:
        Path(path).unlink(missing_ok=True)
    Settings.temp_files.intersection_update(saved_temp_files)

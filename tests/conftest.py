import sys
from pathlib import Path

# The scripts import each other as top-level modules, so put their folder on the path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'centreon_report_to_pdf'))

FIXTURES = Path(__file__).resolve().parent / 'fixtures'

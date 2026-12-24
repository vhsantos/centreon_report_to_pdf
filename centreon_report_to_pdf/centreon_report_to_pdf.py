import os
import sys

# The modules import each other by name, so this folder must be importable (also when installed with pip)
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
if PACKAGE_DIR not in sys.path:
    sys.path.insert(0, PACKAGE_DIR)

import GlobalVars  # noqa: E402
from BuildPDF import build_report  # noqa: E402
from Settings import get_command_line_args  # noqa: E402
from SMTP import sent_pdf_by_email  # noqa: E402


def main():
    """Build the PDF report and send it by email if enabled."""
    # Get and set options from the configuration file and the command line
    get_command_line_args()

    build_report()

    if GlobalVars.send_pdf_by_email is True:
        sent_pdf_by_email()


if __name__ == "__main__":
    main()

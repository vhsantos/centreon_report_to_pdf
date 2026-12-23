import os
import smtplib
import ssl
from email.message import EmailMessage

import GlobalVars
import sys

SMTP_TIMEOUT = 60


def sent_pdf_by_email():

    # Create the email message
    msg = EmailMessage()
    msg['From'] = GlobalVars.email_from
    msg['To'] = ', '.join(GlobalVars.email_to)
    msg['Subject'] = GlobalVars.email_subject

    with open(GlobalVars.email_body_txt_file) as body:
        msg.set_content(body.read())

    # Attach the PDF with its file name only, not the local path
    with open(GlobalVars.pdf_output_file, 'rb') as content_file:
        msg.add_attachment(content_file.read(), maintype='application', subtype='pdf',
                           filename=os.path.basename(GlobalVars.pdf_output_file))

    context = ssl.create_default_context()
    if GlobalVars.email_verify_ssl is False:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    mode = GlobalVars.email_ssl_or_tls

    try:
        if mode == "ssl":
            server = smtplib.SMTP_SSL(GlobalVars.email_server, GlobalVars.email_port,
                                      timeout=SMTP_TIMEOUT, context=context)
        else:
            server = smtplib.SMTP(GlobalVars.email_server, GlobalVars.email_port,
                                  timeout=SMTP_TIMEOUT)

        try:
            server.ehlo_or_helo_if_needed()

            if mode != "ssl":
                if server.has_extn('STARTTLS'):
                    server.starttls(context=context)
                    server.ehlo()
                elif mode == "tls":
                    print("ERROR: The SMTP server doesn't offer STARTTLS, so the email was not sent in plain text. "
                          "Use 'email_ssl_or_tls = ssl' or 'none' if that is really what you want.",
                          file=sys.stderr)
                    sys.exit(1)

            if GlobalVars.email_authentication is True:
                server.login(GlobalVars.email_username, GlobalVars.email_password)

            server.send_message(msg, from_addr=GlobalVars.email_from, to_addrs=GlobalVars.email_to)

        except BaseException:
            server.close()
            raise

        # Already sent: a failing QUIT must not become an error, or a cron retry would send it twice
        try:
            server.quit()
        except (smtplib.SMTPException, OSError):
            server.close()

    except (smtplib.SMTPException, OSError) as e:
        print(f"ERROR: Can't send the email via {GlobalVars.email_server}:{GlobalVars.email_port}: {e}",
              file=sys.stderr)
        sys.exit(1)

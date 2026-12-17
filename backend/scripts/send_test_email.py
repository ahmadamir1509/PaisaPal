"""Check the email settings in backend/.env by sending one test email to yourself.

Run in the backend folder:
    .\\.venv\\Scripts\\python.exe -m scripts.send_test_email
"""

import sys

from config.settings import get_settings
from services.mailer import MailFailed, MailNotConfigured, send_email


def main() -> None:
    to = get_settings().smtp_user
    try:
        send_email(to, "PaisaPal test email", "Your PaisaPal email settings work.")
    except MailNotConfigured:
        sys.exit("Not set up yet: fill in SMTP_USER and SMTP_PASSWORD in backend/.env.")
    except MailFailed as exc:
        sys.exit(f"Failed: {exc}")
    print(f"Sent. Check the inbox of {to}.")


if __name__ == "__main__":
    main()

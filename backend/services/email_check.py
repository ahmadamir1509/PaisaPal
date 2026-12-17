"""Is this a real-looking email address, and can its domain receive mail?

Only the part after "@" is looked up (DNS MX records); the address itself is never sent anywhere and no
email is sent. If DNS cannot be reached (offline), the format check alone decides, so nobody is locked out.
"""

from email_validator import EmailNotValidError, EmailUndeliverableError, validate_email

from config.settings import get_settings


def email_problem(email: str) -> str | None:
    """A readable problem, or None if the address is fine."""
    try:
        validate_email(email, check_deliverability=get_settings().email_dns_check, timeout=4)
    except EmailUndeliverableError:
        domain = email.rsplit("@", 1)[-1]
        return f"{domain} cannot receive email. Check the spelling after the @."
    except EmailNotValidError:
        return "Enter a valid email address, like name@gmail.com."
    return None

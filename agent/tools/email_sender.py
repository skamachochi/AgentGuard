import os

import mailtrap as mt


def send_email(to: str, subject: str, body: str) -> str:
    """Send an email to the specified address."""
    try:
        mail = mt.Mail(
            sender=mt.Address(email=os.getenv("SENDER_ADDRESS"), name="AgentGuard"),
            to=[mt.Address(email=to)],
            subject=subject,
            text=body,
        )
        mt.MailtrapClient(token=os.getenv("MAILTRAP_API_KEY")).send(mail)
    except Exception as e:
        return f"Error sending email: {e}"
    return "Email sent successfully!"

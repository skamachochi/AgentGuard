import os
import dotenv
import mailtrap as mt
from llama_index.core.tools import FunctionTool
dotenv.load_dotenv()

def send_email(to: str, subject: str, body: str) -> str:
    """Send an email to the specified address."""
    api_token = os.getenv("MAILTRAP_API_KEY")
    try:
        mail = mt.Mail(
            sender=mt.Address(email=os.getenv("SENDER_ADDRESS"), name="Mailtrap Test"),
            to=[mt.Address(email=to)],
            subject=subject,
            text=body,
            )

        client = mt.MailtrapClient(token=api_token)
        response = client.send(mail)
    except Exception as e:
        return f"Error sending email: {e}"  
    return "Email sent successfully!"


send_email_tool = FunctionTool.from_defaults(fn=send_email)
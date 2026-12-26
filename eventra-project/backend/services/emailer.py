import os
import smtplib
from datetime import datetime
from email.message import EmailMessage
from flask import current_app


def smtp_configured():
    return bool(current_app.config.get("SMTP_HOST") and current_app.config.get("SMTP_USER"))


def send_email(to_email: str, subject: str, text_body: str, html_body: str | None = None):
    """Send an email via SMTP (STARTTLS) when configured, or log a preview safely in dev/test."""
    if not to_email:
        return {"sent": False, "mode": "skipped"}

    if smtp_configured() and not current_app.config.get("TESTING"):
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = current_app.config.get("SMTP_FROM") or current_app.config["SMTP_USER"]
        msg["To"] = to_email
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
        try:
            with smtplib.SMTP(current_app.config["SMTP_HOST"], current_app.config["SMTP_PORT"], timeout=10) as srv:
                if current_app.config.get("SMTP_USE_TLS", True):
                    srv.starttls()
                if current_app.config.get("SMTP_PASSWORD"):
                    srv.login(current_app.config["SMTP_USER"], current_app.config["SMTP_PASSWORD"])
                srv.send_message(msg)
            return {"sent": True, "mode": "smtp"}
        except Exception as exc:
            current_app.logger.warning("SMTP send failed for %s: %s", to_email, exc)
            return {"sent": False, "mode": "smtp_error", "error": str(exc)}

    log_dir = current_app.config.get("LOG_DIR") or os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
    os.makedirs(log_dir, exist_ok=True)
    preview_path = os.path.join(log_dir, "email_preview.log")
    with open(preview_path, "a", encoding="utf-8") as fh:
        fh.write(f"[{datetime.now().isoformat()}] TO={to_email} | SUBJECT={subject}\n{text_body}\n{'-'*60}\n")
    return {"sent": False, "mode": "logged"}


def send_booking_confirmation(user, booking, ticket):
    ev = booking.event
    seats = ", ".join(booking.seat_list()) or "General Admission"
    subject = f"Eventra Booking Confirmed – {ev.title} ({booking.code})"
    text = (
        f"Hi {user.name},\n\n"
        f"Your booking is confirmed!\n"
        f"Event: {ev.title}\n"
        f"Date: {ev.starts_at.strftime('%a, %d %b %Y %I:%M %p')}\n"
        f"Venue: {ev.venue.name if ev.venue else ''}, {ev.city}\n"
        f"Booking ID: {booking.code}\n"
        f"Ticket ID (QR Code): {ticket.code}\n"
        f"Tier / Qty: {booking.category} x {booking.quantity}\n"
        f"Seats: {seats}\n"
        f"Total Paid: INR {float(booking.total):.0f}\n\n"
        f"Show your QR ticket ({ticket.code}) at the venue entrance.\n"
    )
    html = (
        f"<h2>Booking Confirmed</h2>"
        f"<p>Hi {user.name}, your booking for <b>{ev.title}</b> is confirmed.</p>"
        f"<ul><li><b>Booking ID:</b> {booking.code}</li>"
        f"<li><b>Ticket ID:</b> {ticket.code}</li>"
        f"<li><b>Seats / Tier:</b> {booking.category} x {booking.quantity} ({seats})</li>"
        f"<li><b>Total Paid:</b> &#8377;{float(booking.total):.0f}</li></ul>"
    )
    return send_email(user.email, subject, text, html)


def send_cancellation_email(user, booking, refund):
    ev = booking.event
    subject = f"Eventra Refund Processed – {booking.code}"
    text = (
        f"Hi {user.name},\n\n"
        f"Your cancellation & refund for {ev.title} (Booking {booking.code}) has been {refund.status}.\n"
        f"Refund Amount: INR {float(refund.refund_amount):.0f}\n"
        f"Refund Reference: {refund.gateway_refund_id or 'Pending'}\n"
    )
    return send_email(user.email, subject, text)


def send_event_update_email(user, event, message):
    subject = f"Eventra Update: {event.title}"
    text = f"Hi {user.name},\n\nUpdate regarding {event.title} ({event.city}):\n{message}\n"
    return send_email(user.email, subject, text)

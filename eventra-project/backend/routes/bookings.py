from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from extensions import db
from models import Booking, Ticket, RefundRequest
from utils import current_user, demo_forbidden, create_notification

bp = Blueprint("bookings", __name__, url_prefix="/api")


@bp.get("/bookings/mine")
@jwt_required()
def my_bookings():
    u = current_user()
    q = Booking.query.filter_by(user_id=u.id).order_by(Booking.created_at.desc()).all()
    return jsonify([b.to_dict() for b in q])


@bp.post("/bookings/<int:bid>/cancel")
@jwt_required()
def request_cancellation(bid):
    u = current_user()
    err = demo_forbidden(u, "request booking cancellations or refunds")
    if err:
        return err

    b = db.get_or_404(Booking, bid)
    if b.user_id != u.id:
        return jsonify(error="Forbidden"), 403
    if b.status != "confirmed" or b.payment_status != "paid":
        return jsonify(error="Only confirmed paid bookings can be cancelled"), 400
    if b.event.starts_at < datetime.now():
        return jsonify(error="Past events cannot be cancelled"), 400
    if b.ticket and b.ticket.status == "used":
        return jsonify(error="Checked-in tickets cannot be cancelled"), 400
    if b.refund_request:
        return jsonify(error="A cancellation/refund request already exists for this booking"), 409

    d = request.get_json(silent=True) or {}
    reason = (d.get("reason") or "Schedule change").strip()[:255]

    # Cancellation policy: 100% refund if > 24h before event, 50% if within 24h
    hours_left = (b.event.starts_at - datetime.now()).total_seconds() / 3600.0
    refund_amt = round(float(b.total) * (1.0 if hours_left >= 24 else 0.5), 2)

    req = RefundRequest(
        booking_id=b.id,
        user_id=u.id,
        reason=reason,
        status="pending",
        refund_amount=refund_amt,
    )
    b.refund_status = "pending"
    db.session.add(req)
    create_notification(
        u.id,
        "refund",
        f"Cancellation requested: {b.code}",
        f"Your cancellation request for {b.event.title} (eligible refund ₹{int(refund_amt)}) is pending review.",
        event_id=b.event_id,
        dedupe_key=f"refund-req-{b.id}",
    )
    db.session.commit()
    return jsonify(req.to_dict()), 201


@bp.get("/tickets/<code>")
@jwt_required()
def ticket(code):
    u = current_user()
    t = Ticket.query.filter_by(code=code).first_or_404()
    ev = t.booking.event
    if not (t.booking.user_id == u.id or u.role == "admin" or ev.organizer_id == u.id):
        return jsonify(error="Forbidden"), 403
    if t.booking.status != "confirmed" and not t.booking.is_demo:
        return jsonify(error="Ticket is not active (booking status: " + t.booking.status + ")"), 400
    return jsonify(t.to_dict(qr=True))

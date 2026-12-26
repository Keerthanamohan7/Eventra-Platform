import re
import secrets
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required
from sqlalchemy.exc import IntegrityError
from extensions import db
from models import Event, Booking, BookingSeat, SeatLock, Payment, Ticket, User, Coupon, CouponRedemption
from routes.coupons import evaluate_coupon
from routes.events import cleanup_expired_locks
from services.payment import create_gateway_order, verify_gateway_signature, sign_test_sim_payment, razorpay_configured
from services.emailer import send_booking_confirmation
from utils import (
    current_user,
    demo_forbidden,
    rate_limit,
    MULT,
    seat_tier,
    seat_price,
    tier_price,
    create_notification,
)

bp = Blueprint("payments", __name__, url_prefix="/api/payments")
SEAT_RE = re.compile(r"^[A-H](10|[1-9])$")


@bp.get("/config")
def payment_config():
    return jsonify(
        razorpay_configured=razorpay_configured(),
        key_id=current_app.config.get("RAZORPAY_KEY_ID") or "",
        test_mode=(not razorpay_configured()) or current_app.config.get("RAZORPAY_KEY_ID", "").startswith("rzp_test_"),
    )


@bp.post("/order")
@jwt_required()
@rate_limit(20, 60)
def create_order():
    u = current_user()
    err = demo_forbidden(u, "create genuine bookings or payments")
    if err:
        return err

    d = request.get_json(silent=True) or {}
    idem_key = (d.get("idempotency_key") or "").strip() or None
    if idem_key:
        existing_b = Booking.query.filter_by(idempotency_key=idem_key, user_id=u.id).first()
        if existing_b and existing_b.status in ("pending", "confirmed"):
            pay = existing_b.payments[-1] if existing_b.payments else None
            return jsonify(
                booking=existing_b.to_dict(),
                order_id=existing_b.razorpay_order_id,
                amount=int(round(float(existing_b.total) * 100)),
                currency="INR",
                key_id=current_app.config.get("RAZORPAY_KEY_ID") or "",
                gateway=pay.gateway if pay else "razorpay",
                test_mode=(pay.gateway == "razorpay_test_sim") if pay else True,
            ), 200

    eid = int(d.get("event_id") or 0)
    e = db.session.query(Event).filter_by(id=eid).with_for_update().first()
    if not e or e.approval_status != "approved" or e.starts_at < datetime.now():
        return jsonify(error="Event not available for booking"), 400

    cleanup_expired_locks(e.id)
    now = datetime.now()
    seats = list(dict.fromkeys(d.get("seats") or []))
    lines = []

    if seats:
        if len(seats) > 10 or not all(SEAT_RE.match(s) for s in seats):
            return jsonify(error="Invalid seat selection (1–10 seats, rows A–H)"), 400
        taken = {
            s.label
            for s in BookingSeat.query.join(Booking, BookingSeat.booking_id == Booking.id)
            .join(User, Booking.user_id == User.id)
            .filter(
                BookingSeat.event_id == e.id,
                BookingSeat.label.in_(seats),
                Booking.status == "confirmed",
                Booking.is_demo.is_(False),
                User.is_demo.is_(False),
            )
        }
        if taken:
            return jsonify(error=f"Seats already booked: {', '.join(sorted(taken))}"), 409

        other_locks = SeatLock.query.filter(
            SeatLock.event_id == e.id,
            SeatLock.seat_label.in_(seats),
            SeatLock.expires_at >= now,
            SeatLock.user_id != u.id,
        ).with_for_update().all()
        if other_locks:
            taken_lks = ", ".join(sorted(lk.seat_label for lk in other_locks))
            return jsonify(error=f"Seats temporarily locked by another user: {taken_lks}"), 409

        # Refresh / acquire lock for this user
        expires = now + timedelta(minutes=current_app.config.get("SEAT_LOCK_MINUTES", 10))
        SeatLock.query.filter_by(event_id=e.id, user_id=u.id).delete(synchronize_session=False)
        for s in seats:
            db.session.add(SeatLock(event_id=e.id, seat_label=s, user_id=u.id, expires_at=expires))

        lines = [(s, seat_price(e, s)) for s in seats]
        subtotal = sum(p for _, p in lines)
        qty = len(seats)
        category = "/".join(sorted({seat_tier(s, e) for s in seats}))
    else:
        category = (d.get("category") or "").strip()
        try:
            qty = int(d.get("quantity", 1))
        except (TypeError, ValueError):
            qty = 0
        valid_tiers = set(MULT.keys()) | {t.name for t in (e.ticket_tiers or [])}
        if category not in valid_tiers or not 1 <= qty <= 10:
            return jsonify(error="Choose a valid ticket category and a quantity of 1–10"), 400
        if e.sold() + qty > (e.capacity or 0):
            return jsonify(error="Not enough tickets left"), 409
        for t in (e.ticket_tiers or []):
            if t.name.lower() == category.lower():
                if e.tier_sold(t.name) + qty > t.capacity:
                    return jsonify(error=f"Not enough {t.name} tickets left"), 409
                break
        subtotal = round(tier_price(e, category) * qty, 2)

    discount_amount = 0.0
    coupon_code = None
    if d.get("coupon_code"):
        c, disc, cerr = evaluate_coupon(d["coupon_code"], u.id, e.id, float(subtotal))
        if cerr:
            return jsonify(error=cerr), 400
        discount_amount = disc
        coupon_code = c.code

    final_total = max(1.0, round(float(subtotal) - discount_amount, 2))
    booking_code = "EV-" + secrets.token_hex(3).upper()

    try:
        gw = create_gateway_order(final_total, receipt=booking_code, notes={"event_id": str(e.id), "user_id": str(u.id)})
    except Exception as exc:
        db.session.rollback()
        current_app.logger.error("Payment gateway order error: %s", exc)
        return jsonify(error="Unable to initiate payment order. Please verify gateway credentials."), 502

    b = Booking(
        code=booking_code,
        user_id=u.id,
        event_id=e.id,
        category=category,
        quantity=qty,
        subtotal=subtotal,
        discount_amount=discount_amount,
        coupon_code=coupon_code,
        total=final_total,
        status="pending",
        payment_status="pending",
        razorpay_order_id=gw["order_id"],
        idempotency_key=idem_key,
        seat_labels_snapshot=",".join(seats) if seats else None,
    )
    db.session.add(b)
    db.session.flush()

    p = Payment(
        booking_id=b.id,
        gateway=gw["gateway"],
        order_id=gw["order_id"],
        amount=final_total,
        currency=gw["currency"],
        status="created",
    )
    db.session.add(p)
    db.session.commit()

    return jsonify(
        booking=b.to_dict(),
        order_id=gw["order_id"],
        amount=gw["amount"],
        currency=gw["currency"],
        key_id=gw["key_id"],
        gateway=gw["gateway"],
        test_mode=gw["test_mode"],
    ), 201


@bp.post("/test-sim-sign")
@jwt_required()
def test_sim_sign():
    """Generate test-mode HMAC signature only when gateway is razorpay_test_sim outside production."""
    if current_app.config.get("APP_ENV") == "production" and not current_app.config.get("TESTING"):
        return jsonify(error="Disabled in production"), 403
    u = current_user()
    d = request.get_json(silent=True) or {}
    order_id = (d.get("order_id") or "").strip()
    p = Payment.query.filter_by(order_id=order_id).first_or_404()
    if p.booking.user_id != u.id:
        return jsonify(error="Forbidden"), 403
    if p.gateway != "razorpay_test_sim":
        return jsonify(error="Live Razorpay Checkout must sign this payment"), 400
    payment_id = "pay_sim_" + secrets.token_hex(6)
    sig = sign_test_sim_payment(order_id, payment_id)
    return jsonify(razorpay_order_id=order_id, razorpay_payment_id=payment_id, razorpay_signature=sig)


@bp.post("/verify")
@jwt_required()
@rate_limit(30, 60)
def verify_payment():
    u = current_user()
    err = demo_forbidden(u, "verify payments")
    if err:
        return err

    d = request.get_json(silent=True) or {}
    order_id = (d.get("razorpay_order_id") or d.get("order_id") or "").strip()
    payment_id = (d.get("razorpay_payment_id") or d.get("payment_id") or "").strip()
    signature = (d.get("razorpay_signature") or d.get("signature") or "").strip()
    if not order_id or not payment_id or not signature:
        return jsonify(error="order_id, payment_id, and signature are required"), 400

    p = Payment.query.filter_by(order_id=order_id).with_for_update().first()
    if not p:
        return jsonify(error="Payment order not found"), 404
    b = Booking.query.filter_by(id=p.booking_id).with_for_update().first()
    if not b or b.user_id != u.id:
        return jsonify(error="Forbidden"), 403

    if b.status == "confirmed" and b.payment_status == "paid":
        return jsonify(booking=b.to_dict(), ticket_code=b.ticket.code if b.ticket else None), 200

    if not verify_gateway_signature(order_id, payment_id, signature, gateway=p.gateway):
        p.status = "failed"
        p.failure_reason = "Invalid payment signature"
        b.status = "failed"
        b.payment_status = "failed"
        SeatLock.query.filter_by(event_id=b.event_id, user_id=u.id).delete(synchronize_session=False)
        db.session.commit()
        return jsonify(error="Payment signature verification failed"), 400

    e = Event.query.filter_by(id=b.event_id).with_for_update().first()
    seats = b.seat_list()

    if seats:
        taken = {
            s.label
            for s in BookingSeat.query.join(Booking, BookingSeat.booking_id == Booking.id)
            .join(User, Booking.user_id == User.id)
            .filter(
                BookingSeat.event_id == e.id,
                BookingSeat.label.in_(seats),
                Booking.status == "confirmed",
                Booking.is_demo.is_(False),
                User.is_demo.is_(False),
            )
        }
        if taken:
            p.status = "failed"
            p.failure_reason = "Seat conflict during verification"
            b.status = "failed"
            b.payment_status = "failed"
            db.session.commit()
            return jsonify(error="Some seats were already booked before verification completed"), 409
    else:
        if e.sold() + b.quantity > (e.capacity or 0):
            p.status = "failed"
            p.failure_reason = "Event sold out during verification"
            b.status = "failed"
            b.payment_status = "failed"
            db.session.commit()
            return jsonify(error="Event sold out before payment verification completed"), 409

    # Confirm booking atomically
    p.payment_id = payment_id
    p.signature = signature
    p.status = "paid"
    b.status = "confirmed"
    b.payment_status = "paid"
    b.payment_ref = payment_id
    b.razorpay_payment_id = payment_id

    for s in seats:
        db.session.add(BookingSeat(booking_id=b.id, event_id=e.id, label=s, price=seat_price(e, s)))

    t = Ticket.query.filter_by(booking_id=b.id).first()
    if not t:
        t = Ticket(code=b.code + "-T", booking_id=b.id, status="valid")
        db.session.add(t)
    else:
        t.status = "valid"

    if b.coupon_code:
        c = Coupon.query.filter_by(code=b.coupon_code).with_for_update().first()
        if c:
            c.used_count = int(c.used_count or 0) + 1
            db.session.add(
                CouponRedemption(
                    coupon_id=c.id,
                    user_id=u.id,
                    booking_id=b.id,
                    discount_applied=float(b.discount_amount or 0),
                )
            )

    SeatLock.query.filter_by(event_id=e.id, user_id=u.id).delete(synchronize_session=False)
    create_notification(
        u.id,
        "booking",
        f"Booking confirmed: {e.title}",
        f"Your booking {b.code} (Ticket {t.code}) is confirmed.",
        event_id=e.id,
        dedupe_key=f"booking-confirm-{b.id}",
    )

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Seat conflict. Please try again."), 409

    send_booking_confirmation(u, b, t)
    return jsonify(booking=b.to_dict(), ticket_code=t.code), 200


@bp.post("/fail")
@jwt_required()
def fail_payment():
    u = current_user()
    d = request.get_json(silent=True) or {}
    order_id = (d.get("order_id") or "").strip()
    reason = (d.get("reason") or "Payment cancelled by user").strip()[:255]
    status = "cancelled" if d.get("cancelled") else "failed"

    p = Payment.query.filter_by(order_id=order_id).first()
    if not p:
        return jsonify(error="Payment order not found"), 404
    b = p.booking
    if b.user_id != u.id:
        return jsonify(error="Forbidden"), 403

    if b.status == "pending":
        p.status = status
        p.failure_reason = reason
        b.status = status
        b.payment_status = "failed"
        SeatLock.query.filter_by(event_id=b.event_id, user_id=u.id).delete(synchronize_session=False)
        db.session.commit()
    return jsonify(ok=True, status=b.status)

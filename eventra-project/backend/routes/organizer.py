import os
import uuid
from datetime import datetime, timedelta
from collections import defaultdict
from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
from extensions import db
from models import Event, Artist, Venue, Booking, BookingSeat, Ticket, EventTicketTier, RefundRequest, Follow
from routes.waitlist import promote_waitlist
from services.payment import refund_gateway_payment
from services.emailer import send_cancellation_email, send_event_update_email
from utils import current_user, roles_required, validate_image_upload, create_notification

bp = Blueprint("organizer", __name__, url_prefix="/api/organizer")


def owned(eid):
    u, e = current_user(), db.get_or_404(Event, eid)
    return (e, None) if (u.role == "admin" or e.organizer_id == u.id) else (None, (jsonify(error="Not your event"), 403))


def sync_tiers(e: Event, tiers_data: list):
    if not isinstance(tiers_data, list):
        return
    EventTicketTier.query.filter_by(event_id=e.id).delete(synchronize_session=False)
    total_cap = 0
    for idx, t in enumerate(tiers_data):
        name = str(t.get("name") or "").strip()
        if not name:
            continue
        price = float(t.get("price") or e.base_price)
        cap = max(1, int(t.get("capacity") or 10))
        total_cap += cap
        db.session.add(
            EventTicketTier(
                event_id=e.id,
                name=name[:40],
                price=price,
                capacity=cap,
                row_range=str(t.get("row_range") or "")[:20],
                sort_order=idx,
            )
        )
    if total_cap > 0 and not e.capacity:
        e.capacity = total_cap


def apply(e: Event, d: dict):
    for k in ("title", "category", "genre", "language", "description", "base_price", "capacity", "venue_id", "trending"):
        if k in d:
            setattr(e, k, d[k])
    if d.get("starts_at"):
        e.starts_at = datetime.fromisoformat(d["starts_at"])
    if "artist_ids" in d:
        e.artists = Artist.query.filter(Artist.id.in_(d["artist_ids"])).all()
    if "tiers" in d:
        sync_tiers(e, d["tiers"])
    v = db.session.get(Venue, e.venue_id)
    if v:
        e.city = v.city


def notify_artist_followers(e: Event):
    if e.approval_status != "approved":
        return
    for a in e.artists:
        for f in Follow.query.filter_by(artist_id=a.id).all():
            create_notification(
                f.user_id,
                "artist",
                f"New concert by {a.name}",
                f"{a.name} is performing at {e.title} ({e.city})",
                event_id=e.id,
                dedupe_key=f"artist-{a.id}-event-{e.id}",
            )


def stats(e: Event):
    bks = [b for b in e.bookings if b.status == "confirmed" and not (b.is_demo or (b.user and b.user.is_demo))]
    demo_bks = [b for b in e.bookings if b.status == "confirmed" and (b.is_demo or (b.user and b.user.is_demo))]
    used = sum(b.quantity for b in bks if b.ticket and b.ticket.status == "used")
    by_cat = {}
    daily = defaultdict(lambda: {"tickets": 0, "revenue": 0.0})
    for b in bks:
        c = by_cat.setdefault(b.category or "General", dict(tickets=0, revenue=0.0))
        c["tickets"] += b.quantity
        c["revenue"] += float(b.total)
        day_key = b.created_at.strftime("%Y-%m-%d")
        daily[day_key]["tickets"] += b.quantity
        daily[day_key]["revenue"] += float(b.total)

    tickets_sold = sum(b.quantity for b in bks)
    cap = int(e.capacity or 0)
    pending_refunds = sum(1 for b in e.bookings if b.refund_request and b.refund_request.status == "pending")
    return dict(
        bookings=len(bks),
        tickets_sold=tickets_sold,
        available_tickets=max(0, cap - tickets_sold),
        checked_in=used,
        revenue=sum(float(b.total) for b in bks),
        capacity=cap,
        by_category=by_cat,
        daily_trends=[{"date": k, **v} for k, v in sorted(daily.items())[-14:]],
        pending_refunds=pending_refunds,
        demo_bookings=len(demo_bks),
    )


@bp.get("/events")
@roles_required("organizer", "admin")
def my_events():
    u = current_user()
    q = Event.query if u.role == "admin" else Event.query.filter_by(organizer_id=u.id)
    return jsonify([dict(e.to_dict(), stats=stats(e)) for e in q.order_by(Event.starts_at.desc())])


@bp.post("/events")
@roles_required("organizer", "admin")
def create_event():
    u = current_user()
    d = request.get_json(silent=True) or {}
    if not all(d.get(k) for k in ("title", "category", "venue_id", "starts_at", "base_price")):
        return jsonify(error="title, category, venue_id, starts_at and base_price are required"), 400
    approval = "approved" if (u.role == "admin" or u.organizer_verified) else "pending"
    e = Event(
        organizer_id=u.id,
        title=d["title"],
        category=d["category"],
        venue_id=d["venue_id"],
        base_price=d["base_price"],
        starts_at=datetime.fromisoformat(d["starts_at"]),
        approval_status=approval,
    )
    db.session.add(e)
    db.session.flush()
    apply(e, d)
    notify_artist_followers(e)
    db.session.commit()
    return jsonify(e.to_dict()), 201


@bp.put("/events/<int:eid>")
@roles_required("organizer", "admin")
def update_event(eid):
    e, err = owned(eid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    old_start = e.starts_at
    apply(e, d)
    if d.get("starts_at") and e.starts_at != old_start:
        msg = f"{e.title} has been rescheduled to {e.starts_at.strftime('%a, %d %b %Y %I:%M %p')}."
        for b in e.bookings:
            if b.status == "confirmed" and b.user:
                create_notification(
                    b.user_id, "event_update", f"Event rescheduled: {e.title}", msg, event_id=e.id,
                    dedupe_key=f"resched-{e.id}-{e.starts_at.isoformat()}-{b.user_id}",
                )
                send_event_update_email(b.user, e, msg)
    db.session.commit()
    return jsonify(e.to_dict())


@bp.post("/events/<int:eid>/notify-update")
@roles_required("organizer", "admin")
def notify_event_update(eid):
    e, err = owned(eid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    msg = (d.get("message") or "").strip()
    cancel_event = bool(d.get("cancel_event"))
    if not msg:
        return jsonify(error="Update message is required"), 400
    if cancel_event:
        e.approval_status = "cancelled"
    notified = 0
    for b in e.bookings:
        if b.status == "confirmed" and b.user:
            create_notification(
                b.user_id,
                "event_update",
                f"Event update: {e.title}",
                msg[:255],
                event_id=e.id,
            )
            send_event_update_email(b.user, e, msg)
            notified += 1
    db.session.commit()
    return jsonify(ok=True, notified=notified, approval_status=e.approval_status)


@bp.delete("/events/<int:eid>")
@roles_required("organizer", "admin")
def delete_event(eid):
    e, err = owned(eid)
    if err:
        return err
    db.session.delete(e)
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/events/<int:eid>/poster")
@roles_required("organizer", "admin")
def upload_poster(eid):
    e, err = owned(eid)
    if err:
        return err
    f = request.files.get("file")
    ok, res = validate_image_upload(f)
    if not ok:
        return jsonify(error=res), 400
    name = f"{uuid.uuid4().hex}_{secure_filename(f.filename)}"
    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    f.save(os.path.join(current_app.config["UPLOAD_FOLDER"], name))
    e.poster_url = "/uploads/" + name
    db.session.commit()
    return jsonify(poster_url=e.poster_url)


@bp.get("/events/<int:eid>/attendees")
@roles_required("organizer", "admin")
def attendees(eid):
    e, err = owned(eid)
    if err:
        return err
    return jsonify([
        dict(
            booking=b.code,
            name=b.user.name,
            email=b.user.email,
            category=b.category,
            quantity=b.quantity,
            seats=b.seat_list(),
            ticket=b.ticket.code if b.ticket else None,
            status=b.ticket.state() if b.ticket else b.status,
            is_demo=bool(b.is_demo or (b.user and b.user.is_demo)),
        )
        for b in e.bookings
    ])


@bp.get("/refunds")
@roles_required("organizer", "admin")
def organizer_refunds():
    u = current_user()
    q = RefundRequest.query.join(Booking).join(Event)
    if u.role != "admin":
        q = q.filter(Event.organizer_id == u.id)
    return jsonify([r.to_dict() for r in q.order_by(RefundRequest.created_at.desc()).all()])


@bp.post("/refunds/<int:rid>/decide")
@roles_required("organizer", "admin")
def decide_refund(rid):
    u = current_user()
    r = db.get_or_404(RefundRequest, rid)
    b = r.booking
    e = b.event
    if u.role != "admin" and e.organizer_id != u.id:
        return jsonify(error="Forbidden"), 403
    if r.status != "pending":
        return jsonify(error="Refund request already processed"), 409

    d = request.get_json(silent=True) or {}
    decision = d.get("decision")
    if decision not in ("approve", "reject"):
        return jsonify(error="decision must be approve or reject"), 400

    r.admin_note = (d.get("note") or "").strip()[:255] or None
    r.reviewed_by = u.id
    r.resolved_at = datetime.now()

    if decision == "reject":
        r.status = "rejected"
        b.refund_status = "rejected"
        create_notification(
            b.user_id, "refund", f"Refund rejected: {b.code}",
            f"Your refund request for {e.title} was rejected.", event_id=e.id,
        )
        db.session.commit()
        return jsonify(r.to_dict())

    # Process gateway refund safely & prevent duplicates
    pay = b.payments[-1] if b.payments else None
    gw_name = pay.gateway if pay else "razorpay_test_sim"
    gw_pay_id = b.razorpay_payment_id or (pay.payment_id if pay else "")
    try:
        gw_res = refund_gateway_payment(gw_pay_id, float(r.refund_amount), gateway=gw_name)
    except Exception as exc:
        return jsonify(error=f"Gateway refund failed: {exc}"), 502

    r.status = "processed"
    r.gateway_refund_id = gw_res["refund_id"]
    b.status = "refunded"
    b.payment_status = "refunded"
    b.refund_status = "processed"
    b.refund_amount = r.refund_amount
    b.cancelled_at = datetime.now()
    if pay:
        pay.status = "refunded"
    if b.ticket:
        b.ticket.status = "cancelled"

    # Snapshot seats and free BookingSeat locks for re-booking
    if b.seats:
        b.seat_labels_snapshot = ",".join(s.label for s in b.seats)
        BookingSeat.query.filter_by(booking_id=b.id).delete(synchronize_session=False)

    create_notification(
        b.user_id, "refund", f"Refund processed: {b.code}",
        f"Refund of ₹{int(float(r.refund_amount))} for {e.title} was processed ({r.gateway_refund_id}).",
        event_id=e.id, dedupe_key=f"refund-done-{r.id}",
    )
    db.session.flush()
    promote_waitlist(e.id)
    db.session.commit()
    send_cancellation_email(b.user, b, r)
    return jsonify(r.to_dict())


@bp.post("/checkin")
@roles_required("organizer", "admin")
def checkin():
    """Scan / verify a QR ticket (the QR encodes the ticket code)."""
    u, code = current_user(), (request.get_json(silent=True) or {}).get("ticket_code", "").strip()
    t = Ticket.query.filter_by(code=code).first()
    if not t:
        return jsonify(valid=False, message="Invalid ticket"), 404
    ev = t.booking.event
    if u.role != "admin" and ev.organizer_id != u.id:
        return jsonify(valid=False, message="Ticket is for another organizer's event"), 403
    if t.booking.is_demo or (t.booking.user and t.booking.user.is_demo):
        return jsonify(valid=False, is_demo=True, message="DEMO DATA: Demo account tickets cannot be checked in as genuine attendance"), 403
    if t.booking.status != "confirmed":
        return jsonify(valid=False, message=f"Ticket booking status is {t.booking.status}"), 409
    if t.status == "used":
        return jsonify(valid=False, message="Ticket already used"), 409
    if t.status == "cancelled":
        return jsonify(valid=False, message="Ticket cancelled"), 409
    t.status, t.checked_in_at = "used", datetime.now()
    db.session.commit()
    return jsonify(valid=True, message=f"Valid - {ev.title}, {t.booking.quantity} entry", holder=t.booking.user.name)

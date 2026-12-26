from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required
from extensions import db
from models import Event, WaitlistEntry
from utils import current_user, demo_forbidden, create_notification
from services.emailer import send_event_update_email

bp = Blueprint("waitlist", __name__, url_prefix="/api")


def promote_waitlist(event_id: int):
    """Promote the oldest waiting entry when seats/tickets are freed."""
    e = db.session.get(Event, event_id)
    if not e or e.starts_at < datetime.now():
        return
    # Expire old offers first
    now = datetime.now()
    for stale in WaitlistEntry.query.filter(
        WaitlistEntry.event_id == event_id,
        WaitlistEntry.status == "offered",
        WaitlistEntry.offer_expires_at < now,
    ).all():
        stale.status = "expired"

    avail = e.available_seats()
    if avail <= 0:
        return

    next_entry = (
        WaitlistEntry.query.filter_by(event_id=event_id, status="waiting")
        .filter(WaitlistEntry.quantity <= avail)
        .order_by(WaitlistEntry.created_at.asc())
        .first()
    )
    if not next_entry:
        return

    next_entry.status = "offered"
    next_entry.offer_expires_at = now + timedelta(minutes=current_app.config.get("WAITLIST_OFFER_MINUTES", 30))
    create_notification(
        next_entry.user_id,
        "waitlist",
        f"Tickets available for {e.title}",
        f"{next_entry.quantity} {next_entry.tier_name} ticket(s) are now available! Accept your waitlist offer before it expires.",
        event_id=e.id,
        dedupe_key=f"waitlist-offer-{next_entry.id}",
    )
    if next_entry.user:
        send_event_update_email(
            next_entry.user,
            e,
            f"Tickets are now available for {e.title}! Log into your Eventra Dashboard -> Waitlist tab to accept your offer.",
        )


@bp.post("/events/<int:eid>/waitlist")
@jwt_required()
def join_waitlist(eid):
    u = current_user()
    err = demo_forbidden(u, "join the waiting list")
    if err:
        return err
    e = db.get_or_404(Event, eid)
    if e.starts_at < datetime.now():
        return jsonify(error="Event has already ended"), 400
    if e.available_seats() > 0:
        return jsonify(error="Tickets are still available — you can book directly"), 400

    d = request.get_json(silent=True) or {}
    tier_name = (d.get("tier_name") or "General").strip()
    try:
        qty = max(1, min(10, int(d.get("quantity") or 1)))
    except (TypeError, ValueError):
        qty = 1

    existing = WaitlistEntry.query.filter(
        WaitlistEntry.event_id == eid,
        WaitlistEntry.user_id == u.id,
        WaitlistEntry.status.in_(["waiting", "offered"]),
    ).first()
    if existing:
        return jsonify(error="You are already on the waiting list for this event"), 409

    w = WaitlistEntry(event_id=eid, user_id=u.id, tier_name=tier_name, quantity=qty, status="waiting")
    db.session.add(w)
    db.session.commit()
    pos = WaitlistEntry.query.filter(
        WaitlistEntry.event_id == eid,
        WaitlistEntry.status == "waiting",
        WaitlistEntry.id <= w.id,
    ).count()
    res = w.to_dict()
    res["position"] = pos
    return jsonify(res), 201


@bp.get("/waitlist/mine")
@jwt_required()
def my_waitlist():
    u = current_user()
    entries = WaitlistEntry.query.filter_by(user_id=u.id).order_by(WaitlistEntry.created_at.desc()).all()
    out = []
    for w in entries:
        d = w.to_dict()
        if w.status == "waiting":
            d["position"] = WaitlistEntry.query.filter(
                WaitlistEntry.event_id == w.event_id,
                WaitlistEntry.status == "waiting",
                WaitlistEntry.id <= w.id,
            ).count()
        out.append(d)
    return jsonify(out)


@bp.post("/waitlist/<int:wid>/respond")
@jwt_required()
def respond_waitlist(wid):
    u = current_user()
    w = db.get_or_404(WaitlistEntry, wid)
    if w.user_id != u.id:
        return jsonify(error="Forbidden"), 403
    if w.status != "offered":
        return jsonify(error="No active offer to respond to"), 400
    if w.offer_expires_at and w.offer_expires_at < datetime.now():
        w.status = "expired"
        promote_waitlist(w.event_id)
        db.session.commit()
        return jsonify(error="Offer has expired"), 410

    action = (request.get_json(silent=True) or {}).get("action")
    if action not in ("accept", "decline"):
        return jsonify(error="action must be accept or decline"), 400
    if action == "accept":
        w.status = "accepted"
        db.session.commit()
        return jsonify(entry=w.to_dict(), event_id=w.event_id)
    w.status = "declined"
    promote_waitlist(w.event_id)
    db.session.commit()
    return jsonify(entry=w.to_dict())

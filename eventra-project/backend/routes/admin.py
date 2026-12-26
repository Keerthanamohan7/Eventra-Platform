from flask import Blueprint, request, jsonify
from sqlalchemy import func, and_, or_
from sqlalchemy.exc import IntegrityError
from extensions import db
from models import User, Event, Artist, Venue, Booking, Ticket, Review, RefundRequest, Coupon
from routes.organizer import decide_refund
from utils import roles_required, paginate_list, create_notification

bp = Blueprint("admin", __name__, url_prefix="/api")

RESOURCES = {
    "users": (User, lambda x: x.to_dict()),
    "events": (
        Event,
        lambda x: dict(
            id=x.id,
            title=x.title,
            category=x.category,
            genre=x.genre,
            city=x.city,
            approval_status=x.approval_status,
            starts_at=x.starts_at.isoformat(),
            base_price=float(x.base_price),
            sold=x.sold(),
        ),
    ),
    "artists": (Artist, lambda x: dict(id=x.id, name=x.name, genre=x.genre)),
    "venues": (Venue, lambda x: dict(id=x.id, name=x.name, city=x.city, capacity=x.capacity)),
    "bookings": (
        Booking,
        lambda x: dict(
            id=x.id,
            code=x.code,
            user=x.user.name,
            event=x.event.title,
            category=x.category,
            quantity=x.quantity,
            total=float(x.total),
            status=x.status,
            payment_status=x.payment_status,
            is_demo=bool(x.is_demo or x.user.is_demo),
        ),
    ),
    "tickets": (
        Ticket,
        lambda x: dict(
            id=x.id,
            code=x.code,
            user=x.booking.user.name,
            event=x.booking.event.title,
            status=x.state(),
            is_demo=bool(x.booking.is_demo or x.booking.user.is_demo),
        ),
    ),
    "reviews": (
        Review,
        lambda x: dict(
            id=x.id,
            user=x.user.name,
            event=x.event.title,
            overall=round((x.organisation + x.venue_rating + x.sound) / 3, 1),
            comment=x.comment,
            is_demo=bool(x.is_demo or x.user.is_demo),
        ),
    ),
}


@bp.get("/admin/stats")
@roles_required("admin")
def stats():
    genuine_booking = and_(Booking.status == "confirmed", Booking.is_demo.is_(False), User.is_demo.is_(False))
    demo_booking = and_(Booking.status == "confirmed", or_(Booking.is_demo.is_(True), User.is_demo.is_(True)))
    top = lambda col: [
        dict(name=n, tickets=int(t or 0))
        for n, t in db.session.query(col, func.sum(Booking.quantity))
        .select_from(Event)
        .join(Booking, Booking.event_id == Event.id)
        .join(User, Booking.user_id == User.id)
        .filter(genuine_booking)
        .group_by(col)
        .order_by(func.sum(Booking.quantity).desc())
        .limit(5)
    ]
    revenue = (
        db.session.query(func.coalesce(func.sum(Booking.total), 0))
        .select_from(Booking)
        .join(User, Booking.user_id == User.id)
        .filter(genuine_booking)
        .scalar()
    )
    demo_revenue = (
        db.session.query(func.coalesce(func.sum(Booking.total), 0))
        .select_from(Booking)
        .join(User, Booking.user_id == User.id)
        .filter(demo_booking)
        .scalar()
    )
    return jsonify(
        users=User.query.filter(User.is_demo.is_(False)).count(),
        demo_users=User.query.filter(User.is_demo.is_(True)).count(),
        events=Event.query.count(),
        pending_events=Event.query.filter_by(approval_status="pending").count(),
        pending_refunds=RefundRequest.query.filter_by(status="pending").count(),
        active_coupons=Coupon.query.filter_by(active=True).count(),
        bookings=Booking.query.join(User, Booking.user_id == User.id).filter(genuine_booking).count(),
        demo_bookings=Booking.query.join(User, Booking.user_id == User.id).filter(demo_booking).count(),
        revenue=float(revenue),
        demo_revenue=float(demo_revenue),
        demo_reviews=Review.query.join(User, Review.user_id == User.id)
        .filter(or_(Review.is_demo.is_(True), User.is_demo.is_(True)))
        .count(),
        popular_events=top(Event.title),
        popular_cities=top(Event.city),
        popular_categories=top(Event.category),
    )


@bp.get("/admin/pending-events")
@roles_required("admin")
def pending_events():
    evs = Event.query.filter(Event.approval_status.in_(["pending", "rejected"])).order_by(Event.created_at.desc()).all()
    return jsonify([e.to_dict() for e in evs])


@bp.post("/admin/events/<int:eid>/approve")
@roles_required("admin")
def approve_event(eid):
    e = db.get_or_404(Event, eid)
    e.approval_status = "approved"
    e.rejection_reason = None
    if e.organizer_id:
        create_notification(
            e.organizer_id, "event_update", f"Event approved: {e.title}",
            f"Your event '{e.title}' has been approved and is now live!", event_id=e.id,
        )
    db.session.commit()
    return jsonify(e.to_dict())


@bp.post("/admin/events/<int:eid>/reject")
@roles_required("admin")
def reject_event(eid):
    e = db.get_or_404(Event, eid)
    reason = ((request.get_json(silent=True) or {}).get("reason") or "Does not meet listing guidelines").strip()[:255]
    e.approval_status = "rejected"
    e.rejection_reason = reason
    if e.organizer_id:
        create_notification(
            e.organizer_id, "event_update", f"Event needs changes: {e.title}",
            f"'{e.title}' was rejected: {reason}", event_id=e.id,
        )
    db.session.commit()
    return jsonify(e.to_dict())


@bp.post("/admin/users/<int:uid>/verify-organizer")
@roles_required("admin")
def verify_organizer(uid):
    u = db.get_or_404(User, uid)
    d = request.get_json(silent=True) or {}
    u.organizer_verified = bool(d.get("verified", not u.organizer_verified))
    db.session.commit()
    return jsonify(u.to_dict())


@bp.get("/admin/refunds")
@roles_required("admin")
def admin_refunds():
    return jsonify([r.to_dict() for r in RefundRequest.query.order_by(RefundRequest.created_at.desc()).all()])


@bp.post("/admin/refunds/<int:rid>/decide")
@roles_required("admin")
def admin_decide_refund(rid):
    return decide_refund(rid)


@bp.get("/admin/<res>")
@roles_required("admin")
def list_res(res):
    if res not in RESOURCES:
        return jsonify(error="Unknown resource"), 404
    model, ser = RESOURCES[res]
    items = [ser(x) for x in model.query.order_by(model.id.desc()).all()]
    if request.args.get("page") is not None:
        return jsonify(paginate_list(items, int(request.args.get("page", 1)), int(request.args.get("per_page", 20))))
    return jsonify(items)


@bp.delete("/admin/<res>/<int:rid>")
@roles_required("admin")
def delete_res(res, rid):
    if res not in RESOURCES:
        return jsonify(error="Unknown resource"), 404
    obj = db.get_or_404(RESOURCES[res][0], rid)
    try:
        db.session.delete(obj)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify(error="Cannot delete: other records depend on it"), 409
    return jsonify(ok=True)


@bp.post("/artists")
@roles_required("organizer", "admin")
def add_artist():
    d = request.get_json(silent=True) or {}
    if not d.get("name"):
        return jsonify(error="Name required"), 400
    a = Artist(name=d["name"], genre=d.get("genre"), bio=d.get("bio"), popular_songs=d.get("songs", ""))
    db.session.add(a)
    db.session.commit()
    return jsonify(a.to_dict()), 201


@bp.post("/venues")
@roles_required("organizer", "admin")
def add_venue():
    d = request.get_json(silent=True) or {}
    if not d.get("name") or not d.get("city"):
        return jsonify(error="Name and city required"), 400
    v = Venue(
        name=d["name"],
        city=d["city"],
        address=d.get("address"),
        capacity=d.get("capacity", 80),
        latitude=d.get("latitude"),
        longitude=d.get("longitude"),
        facilities=d.get("facilities", ""),
    )
    db.session.add(v)
    db.session.commit()
    return jsonify(v.to_dict()), 201

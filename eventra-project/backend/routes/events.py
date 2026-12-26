import math
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity, verify_jwt_in_request
from sqlalchemy import or_, func
from sqlalchemy.orm import selectinload
from extensions import db
from models import Event, Artist, Venue, User, Booking, BookingSeat, SeatLock, Favorite, Follow, EventView
from utils import recommend, similar_events, trending_score, seat_tier, seat_price, paginate_list, current_user, demo_forbidden

bp = Blueprint("events", __name__, url_prefix="/api")


def eager_events(q):
    return q.options(
        selectinload(Event.venue),
        selectinload(Event.artists),
        selectinload(Event.ticket_tiers),
        selectinload(Event.bookings),
        selectinload(Event.reviews),
        selectinload(Event.organizer),
    )


def upcoming_approved():
    return eager_events(
        Event.query.filter(Event.starts_at >= datetime.now(), Event.approval_status == "approved")
    )


def cleanup_expired_locks(event_id: int | None = None):
    q = SeatLock.query.filter(SeatLock.expires_at < datetime.now())
    if event_id is not None:
        q = q.filter(SeatLock.event_id == event_id)
    deleted = q.delete(synchronize_session=False)
    if deleted:
        db.session.commit()


def get_optional_uid():
    try:
        verify_jwt_in_request(optional=True)
        uid = get_jwt_identity()
        return int(uid) if uid else None
    except Exception:
        return None


def listing(q, paginate=True):
    items = [e.to_dict() for e in q]
    if paginate and request.args.get("page") is not None:
        try:
            page = int(request.args.get("page", 1))
            per_page = int(request.args.get("per_page", 12))
        except ValueError:
            return jsonify(error="Invalid pagination parameters"), 400
        return jsonify(paginate_list(items, page, per_page))
    resp = jsonify(items)
    resp.headers["X-Total-Count"] = str(len(items))
    return resp


@bp.get("/events")
def list_events():
    a = request.args
    q = eager_events(Event.query.join(Venue, Event.venue_id == Venue.id).outerjoin(Event.artists))
    if a.get("past") != "1":
        q = q.filter(Event.starts_at >= datetime.now())
    q = q.filter(Event.approval_status == "approved")

    if a.get("q"):
        like = f"%{a['q']}%"
        q = q.filter(
            or_(
                Event.title.like(like),
                Artist.name.like(like),
                Venue.name.like(like),
                Event.genre.like(like),
                Event.language.like(like),
                Event.city.like(like),
            )
        )
    if a.get("category"):
        q = q.filter(Event.category == a["category"])
    if a.get("genre"):
        q = q.filter(Event.genre.like(f"%{a['genre']}%"))
    if a.get("language"):
        q = q.filter(Event.language.like(f"%{a['language']}%"))
    if a.get("city"):
        q = q.filter(Event.city == a["city"])
    if a.get("date"):
        q = q.filter(func.date(Event.starts_at) == a["date"])
    if a.get("min_price", "").isdigit():
        q = q.filter(Event.base_price >= int(a["min_price"]))
    if a.get("max_price", "").isdigit():
        q = q.filter(Event.base_price <= int(a["max_price"]))

    return listing(q.distinct().order_by(Event.starts_at).all())


@bp.get("/events/meta")
def events_meta():
    rows = Event.query.filter(Event.approval_status == "approved", Event.starts_at >= datetime.now()).all()
    genres = sorted({g.strip() for e in rows if e.genre for g in e.genre.split(",") if g.strip()})
    languages = sorted({l.strip() for e in rows if e.language for l in e.language.split(",") if l.strip()})
    cities = sorted({v.city for v in Venue.query.all() if v.city})
    return jsonify(genres=genres, languages=languages, cities=cities)


@bp.get("/events/upcoming")
def upcoming_events():
    limit = min(50, max(1, int(request.args.get("limit", 24))))
    return listing(upcoming_approved().order_by(Event.starts_at).limit(limit).all(), paginate=False)


@bp.get("/events/trending")
def trending():
    limit = min(24, max(1, int(request.args.get("limit", 12))))
    rows = upcoming_approved().all()
    rows.sort(key=lambda e: (-trending_score(e), e.starts_at))
    return listing(rows[:limit], paginate=False)


@bp.get("/events/recently-viewed")
@jwt_required()
def recently_viewed():
    uid = current_user().id
    views = (
        EventView.query.filter_by(user_id=uid)
        .order_by(EventView.viewed_at.desc())
        .limit(8)
        .all()
    )
    evs = [v.event.to_dict() for v in views if v.event and v.event.approval_status == "approved"]
    return jsonify(evs)


def haversine(lat1, lon1, lat2, lon2):
    r = math.radians
    a = math.sin(r(lat2 - lat1) / 2) ** 2 + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(r(lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


@bp.get("/events/near")
def near():
    try:
        lat, lng = float(request.args["lat"]), float(request.args["lng"])
    except (KeyError, ValueError):
        return jsonify(error="Valid lat and lng query parameters are required"), 400
    out = []
    for e in upcoming_approved().all():
        if e.venue and e.venue.latitude is not None and e.venue.longitude is not None:
            d = e.to_dict()
            d["distance_km"] = round(haversine(lat, lng, e.venue.latitude, e.venue.longitude), 1)
            out.append(d)
    return jsonify(sorted(out, key=lambda x: x["distance_km"])[:12])


@bp.get("/events/<int:eid>")
def event_detail(eid):
    e = db.get_or_404(Event, eid)
    uid = get_optional_uid()

    # Record view safely for trending & recently viewed
    if e.approval_status == "approved":
        e.view_count = int(e.view_count or 0) + 1
        if uid:
            ev_view = EventView.query.filter_by(user_id=uid, event_id=eid).first()
            if ev_view:
                ev_view.viewed_at = datetime.now()
            else:
                db.session.add(EventView(user_id=uid, event_id=eid, viewed_at=datetime.now()))
        db.session.commit()

    d = e.to_dict()
    d["saved"] = bool(uid and Favorite.query.filter_by(user_id=uid, kind="event", ref_id=eid).first())
    return jsonify(d)


@bp.get("/events/<int:eid>/similar")
def event_similar(eid):
    e = db.get_or_404(Event, eid)
    return jsonify([x.to_dict() for x in similar_events(e, limit=4)])


@bp.get("/events/<int:eid>/seats")
def seats(eid):
    e = db.get_or_404(Event, eid)
    uid = get_optional_uid()
    cleanup_expired_locks(eid)

    taken = {
        s.label
        for s in BookingSeat.query.join(Booking, BookingSeat.booking_id == Booking.id)
        .join(User, Booking.user_id == User.id)
        .filter(
            BookingSeat.event_id == eid,
            Booking.status == "confirmed",
            Booking.is_demo.is_(False),
            User.is_demo.is_(False),
        )
    }
    locks = {
        lk.seat_label: lk
        for lk in SeatLock.query.filter(SeatLock.event_id == eid, SeatLock.expires_at >= datetime.now()).all()
    }

    out = []
    for row in "ABCDEFGH":
        for n in range(1, 11):
            label = f"{row}{n}"
            lk = locks.get(label)
            locked_by_me = bool(lk and uid and lk.user_id == uid)
            locked = bool(lk and not locked_by_me)
            out.append(
                dict(
                    label=label,
                    row=row,
                    number=n,
                    tier=seat_tier(label, e),
                    price=seat_price(e, label),
                    booked=label in taken,
                    locked=locked,
                    locked_by_me=locked_by_me,
                    lock_expires_at=lk.expires_at.isoformat() if lk else None,
                )
            )
    return jsonify(out)


@bp.post("/events/<int:eid>/seats/lock")
@jwt_required()
def lock_seats(eid):
    u = current_user()
    err = demo_forbidden(u, "lock seats for checkout")
    if err:
        return err
    e = db.get_or_404(Event, eid)
    if e.starts_at < datetime.now() or e.approval_status != "approved":
        return jsonify(error="Event not available for seat locking"), 400

    d = request.get_json(silent=True) or {}
    seats_req = list(dict.fromkeys(d.get("seats") or []))
    if not seats_req or len(seats_req) > 10:
        return jsonify(error="Select 1 to 10 seats to lock"), 400

    cleanup_expired_locks(eid)
    now = datetime.now()
    expires = now + timedelta(minutes=current_app.config.get("SEAT_LOCK_MINUTES", 10))

    # Row-level check inside transaction
    booked = {
        s.label
        for s in BookingSeat.query.join(Booking, BookingSeat.booking_id == Booking.id)
        .join(User, Booking.user_id == User.id)
        .filter(
            BookingSeat.event_id == eid,
            BookingSeat.label.in_(seats_req),
            Booking.status == "confirmed",
            Booking.is_demo.is_(False),
            User.is_demo.is_(False),
        )
    }
    if booked:
        return jsonify(error=f"Seats already booked: {', '.join(sorted(booked))}"), 409

    existing_locks = SeatLock.query.filter(
        SeatLock.event_id == eid, SeatLock.seat_label.in_(seats_req), SeatLock.expires_at >= now
    ).with_for_update().all()
    taken_by_other = [lk.seat_label for lk in existing_locks if lk.user_id != u.id]
    if taken_by_other:
        return jsonify(error=f"Seats temporarily locked by another buyer: {', '.join(sorted(taken_by_other))}"), 409

    # Replace any previous locks held by this user on this event so abandoned picks unlock
    SeatLock.query.filter_by(event_id=eid, user_id=u.id).delete(synchronize_session=False)
    for label in seats_req:
        db.session.add(SeatLock(event_id=eid, seat_label=label, user_id=u.id, expires_at=expires))
    db.session.commit()
    return jsonify(locked_seats=seats_req, expires_at=expires.isoformat()), 200


@bp.delete("/events/<int:eid>/seats/lock")
@jwt_required()
def release_seats(eid):
    u = current_user()
    SeatLock.query.filter_by(event_id=eid, user_id=u.id).delete(synchronize_session=False)
    db.session.commit()
    return jsonify(ok=True)


@bp.get("/artists")
def artists():
    return jsonify([a.to_dict() for a in Artist.query.order_by(Artist.name)])


@bp.get("/artists/<int:aid>")
def artist_detail(aid):
    a = db.get_or_404(Artist, aid)
    now, uid = datetime.now(), get_optional_uid()
    d = a.to_dict()
    approved = [e for e in a.events if e.approval_status == "approved"]
    d["upcoming"] = [e.to_dict() for e in sorted(approved, key=lambda e: e.starts_at) if e.starts_at >= now]
    d["past"] = [e.to_dict() for e in sorted(approved, key=lambda e: e.starts_at, reverse=True) if e.starts_at < now]
    d["followers"] = Follow.query.join(User, Follow.user_id == User.id).filter(
        Follow.artist_id == aid, User.is_demo.is_(False)
    ).count()
    d["following"] = bool(uid and Follow.query.filter_by(user_id=uid, artist_id=aid).first())
    d["saved"] = bool(uid and Favorite.query.filter_by(user_id=uid, kind="artist", ref_id=aid).first())
    return jsonify(d)


@bp.get("/venues")
def venues():
    return jsonify([v.to_dict() for v in Venue.query.order_by(Venue.name)])


@bp.get("/venues/<int:vid>")
def venue_detail(vid):
    v = db.get_or_404(Venue, vid)
    uid = get_optional_uid()
    d = v.to_dict()
    d["upcoming"] = [e.to_dict() for e in upcoming_approved().filter_by(venue_id=vid).order_by(Event.starts_at)]
    d["saved"] = bool(uid and Favorite.query.filter_by(user_id=uid, kind="venue", ref_id=vid).first())
    return jsonify(d)


@bp.get("/recommendations")
def recommendations():
    uid = get_optional_uid()
    if not uid:
        rows = upcoming_approved().all()
        rows.sort(key=lambda e: (-trending_score(e), e.starts_at))
        return jsonify([e.to_dict() for e in rows[:8]])
    u = db.session.get(User, uid)
    if not u:
        rows = upcoming_approved().all()
        rows.sort(key=lambda e: (-trending_score(e), e.starts_at))
        return jsonify([e.to_dict() for e in rows[:8]])
    return jsonify([e.to_dict() for e in recommend(u)[:8]])

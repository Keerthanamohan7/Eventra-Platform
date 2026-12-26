from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, verify_jwt_in_request
from extensions import db
from models import Event, Artist, Venue, Review, Favorite, Follow, Booking, User, Notification
from utils import current_user, demo_forbidden, create_notification

bp = Blueprint("social", __name__, url_prefix="/api")


def eligible(uid, e):
    """Only users with a completed confirmed booking (event finished or ticket checked-in) may review."""
    for b in Booking.query.filter_by(user_id=uid, event_id=e.id, status="confirmed"):
        if e.starts_at < datetime.now() or (b.ticket and b.ticket.status == "used"):
            return True
    return False


@bp.get("/events/<int:eid>/reviews")
def event_reviews(eid):
    e = db.get_or_404(Event, eid)
    try:
        verify_jwt_in_request(optional=True)
        uid = get_jwt_identity()
    except Exception:
        uid = None
    u = db.session.get(User, int(uid)) if uid else None
    can = bool(u) and not u.is_demo and eligible(u.id, e) and not Review.query.filter_by(user_id=u.id, event_id=eid).first()
    return jsonify(reviews=[r.to_dict() for r in e.reviews], can_review=can)


@bp.post("/events/<int:eid>/reviews")
@jwt_required()
def add_review(eid):
    u, e, d = current_user(), db.get_or_404(Event, eid), request.get_json(silent=True) or {}
    err = demo_forbidden(u, "submit genuine reviews or ratings")
    if err:
        return err
    if not eligible(u.id, e):
        return jsonify(error="Only users with a completed booking can review"), 403
    if Review.query.filter_by(user_id=u.id, event_id=eid).first():
        return jsonify(error="Already reviewed"), 409
    clamp = lambda v: max(1, min(5, int(v or 5)))
    r = Review(
        user_id=u.id,
        event_id=eid,
        organisation=clamp(d.get("organisation")),
        venue_rating=clamp(d.get("venue_rating")),
        sound=clamp(d.get("sound")),
        comment=d.get("comment", ""),
    )
    db.session.add(r)
    db.session.commit()
    return jsonify(r.to_dict()), 201


@bp.get("/reviews/mine")
@jwt_required()
def my_reviews():
    return jsonify([r.to_dict() for r in Review.query.filter_by(user_id=current_user().id)])


@bp.get("/favorites")
@jwt_required()
def favorites():
    uid = current_user().id
    favs = Favorite.query.filter_by(user_id=uid).all()
    ids = lambda k: [f.ref_id for f in favs if f.kind == k]
    following = [f.artist_id for f in Follow.query.filter_by(user_id=uid)]
    artist_ids = set(ids("artist")) | set(following)
    return jsonify(
        events=[e.to_dict() for e in Event.query.filter(Event.id.in_(ids("event")))] if ids("event") else [],
        artists=[a.to_dict() for a in Artist.query.filter(Artist.id.in_(artist_ids))] if artist_ids else [],
        venues=[v.to_dict() for v in Venue.query.filter(Venue.id.in_(ids("venue")))] if ids("venue") else [],
        following=following,
    )


@bp.post("/favorites")
@jwt_required()
def toggle_favorite():
    u, d = current_user(), request.get_json(silent=True) or {}
    err = demo_forbidden(u, "modify wishlist or favorites")
    if err:
        return err
    uid = u.id
    if d.get("kind") not in ("event", "artist", "venue"):
        return jsonify(error="Invalid kind"), 400
    f = Favorite.query.filter_by(user_id=uid, kind=d["kind"], ref_id=d.get("ref_id")).first()
    if f:
        db.session.delete(f)
    else:
        db.session.add(Favorite(user_id=uid, kind=d["kind"], ref_id=d["ref_id"]))
    db.session.commit()
    return jsonify(saved=not f)


@bp.post("/artists/<int:aid>/follow")
@jwt_required()
def follow(aid):
    u = current_user()
    err = demo_forbidden(u, "follow or unfollow artists")
    if err:
        return err
    uid = u.id
    db.get_or_404(Artist, aid)
    f = Follow.query.filter_by(user_id=uid, artist_id=aid).first()
    if f:
        db.session.delete(f)
    else:
        db.session.add(Follow(user_id=uid, artist_id=aid))
    db.session.commit()
    return jsonify(following=not f)


@bp.get("/notifications")
@jwt_required()
def notifications():
    """Persist deduplicated followed-artist announcements and return user's notifications."""
    u = current_user()
    ids = [f.artist_id for f in Follow.query.filter_by(user_id=u.id)]
    if ids:
        since = datetime.now() - timedelta(days=30)
        evs = Event.query.filter(
            Event.created_at >= since,
            Event.starts_at >= datetime.now(),
            Event.approval_status == "approved",
        ).all()
        for e in evs:
            for a in e.artists:
                if a.id in ids:
                    create_notification(
                        u.id,
                        "artist",
                        f"New concert by {a.name}",
                        f"{a.name} is performing at {e.title} ({e.city})",
                        event_id=e.id,
                        dedupe_key=f"artist-{a.id}-event-{e.id}",
                    )
        db.session.commit()

    rows = Notification.query.filter_by(user_id=u.id).order_by(Notification.created_at.desc()).limit(30).all()
    return jsonify([dict(r.to_dict(), is_demo=bool(u.is_demo)) for r in rows])


@bp.post("/notifications/read")
@jwt_required()
def mark_notifications_read():
    u = current_user()
    d = request.get_json(silent=True) or {}
    nid = d.get("id")
    q = Notification.query.filter_by(user_id=u.id)
    if nid:
        q = q.filter_by(id=int(nid))
    q.update({"is_read": True}, synchronize_session=False)
    db.session.commit()
    return jsonify(ok=True)

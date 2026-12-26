import io
import base64
import time
import threading
import qrcode
from datetime import datetime
from functools import wraps
from PIL import Image
from flask import jsonify, request, current_app
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
from extensions import db
from models import User, Event, Favorite, Follow, Notification

MULT = {
    "General": 1.0,
    "Silver": 1.3,
    "Gold": 1.8,
    "Platinum": 2.4,
    "VIP": 3.0,
    # Legacy aliases preserved for backwards compatibility
    "Regular": 1.0,
    "Premium": 1.8,
}
CATEGORIES = ["Music", "Comedy", "Theatre", "Festival", "Sports", "Workshop"]
DEFAULT_5_TIERS = [
    ("VIP", 3.0, 10, "A"),
    ("Platinum", 2.4, 10, "B"),
    ("Gold", 1.8, 10, "C"),
    ("Silver", 1.3, 20, "D-E"),
    ("General", 1.0, 30, "F-H"),
]

_RL_LOCK = threading.Lock()
_RL_BUCKETS: dict[str, list[float]] = {}


def current_user():
    uid = get_jwt_identity()
    return db.session.get(User, int(uid)) if uid else None


def demo_forbidden(u=None, action="perform this action"):
    u = u or current_user()
    if u and u.is_demo:
        return jsonify(error=f"DEMO ACCOUNT: Read-only mode. Demo accounts cannot {action}."), 403
    return None


def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **k):
            verify_jwt_in_request()
            u = current_user()
            if not u or u.is_demo or u.role not in roles:
                return jsonify(error="Forbidden"), 403
            return fn(*a, **k)
        return wrapper
    return deco


def rate_limit(max_calls: int, window_sec: int = 60):
    """Lightweight sliding-window rate limiter keyed by client IP and endpoint."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **k):
            if current_app.config.get("TESTING") and not current_app.config.get("ENABLE_RATE_LIMIT_IN_TESTS"):
                return fn(*a, **k)
            ip = request.headers.get("X-Forwarded-For", request.remote_addr or "local").split(",")[0].strip()
            key = f"{request.endpoint}:{ip}"
            now = time.monotonic()
            with _RL_LOCK:
                hits = [t for t in _RL_BUCKETS.get(key, []) if now - t < window_sec]
                if len(hits) >= max_calls:
                    _RL_BUCKETS[key] = hits
                    return jsonify(error="Too many requests. Please slow down and try again."), 429
                hits.append(now)
                _RL_BUCKETS[key] = hits
            return fn(*a, **k)
        return wrapper
    return deco


def event_uses_extended_tiers(event: Event) -> bool:
    names = {t.name for t in (event.ticket_tiers or [])}
    return bool(names & {"General", "Silver", "Gold", "Platinum"})


def seat_tier(label: str, event: Event | None = None) -> str:
    row = label[0].upper()
    if event and event_uses_extended_tiers(event):
        if row == "A":
            return "VIP"
        if row == "B":
            return "Platinum"
        if row == "C":
            return "Gold"
        if row in "DE":
            return "Silver"
        return "General"
    # Legacy 3-tier mapping: rows A-B VIP, C-D Premium, E-H Regular
    return "VIP" if row in "AB" else "Premium" if row in "CD" else "Regular"


def tier_price(event: Event, tier_name: str) -> float:
    for t in (event.ticket_tiers or []):
        if t.name.lower() == tier_name.lower():
            return float(t.price)
    return float(round(float(event.base_price) * MULT.get(tier_name, 1.0)))


def seat_price(event: Event, label: str) -> float:
    return tier_price(event, seat_tier(label, event))


def qr_data_url(text: str) -> str:
    buf = io.BytesIO()
    qrcode.make(text).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def validate_image_upload(file_storage) -> tuple[bool, str]:
    if not file_storage or not file_storage.filename or "." not in file_storage.filename:
        return False, "Upload a valid png, jpg, webp, or gif image."
    ext = file_storage.filename.rsplit(".", 1)[-1].lower()
    if ext not in {"png", "jpg", "jpeg", "webp", "gif"}:
        return False, "Allowed image formats: png, jpg, webp, gif."
    try:
        pos = file_storage.stream.tell()
        img = Image.open(file_storage.stream)
        img.verify()
        file_storage.stream.seek(pos)
    except Exception:
        return False, "Invalid or corrupted image file."
    return True, ext


def trending_score(e: Event) -> float:
    fav_count = Favorite.query.filter_by(kind="event", ref_id=e.id).count()
    return (e.sold() * 5.0) + (fav_count * 2.0) + (int(e.view_count or 0) * 0.5) + (3.0 if e.trending else 0.0)


def recommend(u: User):
    """Content-based recommendation using interests, genres, languages, budget, history, favorites, and city."""
    favs = Favorite.query.filter_by(user_id=u.id).all()
    ids = lambda kind: {f.ref_id for f in favs if f.kind == kind}
    fav_events = Event.query.filter(Event.id.in_(ids("event"))).all() if ids("event") else []
    fav_cats = {e.category for e in fav_events}
    fav_genres = {(e.genre or "").lower() for e in fav_events if e.genre}
    booked_cats = {b.event.category for b in u.bookings if b.event}
    booked_genres = {(b.event.genre or "").lower() for b in u.bookings if b.event and b.event.genre}

    interests = {i.strip() for i in (u.interests or "").split(",") if i.strip()}
    pref_genres = {g.strip().lower() for g in (u.preferred_genres or "").split(",") if g.strip()}
    pref_langs = {l.strip().lower() for l in (u.preferred_languages or "").split(",") if l.strip()}
    follows = {f.artist_id for f in Follow.query.filter_by(user_id=u.id)}
    fav_artists, fav_venues = ids("artist") | follows, ids("venue")

    scored = []
    q = Event.query.filter(Event.starts_at >= datetime.now(), Event.approval_status == "approved")
    for e in q:
        eg = (e.genre or "").lower()
        el = (e.language or "").lower()
        s = (
            (3 if e.category in interests else 0)
            + (2 if e.category in booked_cats else 0)
            + (1 if e.category in fav_cats else 0)
            + (4 if eg and any(pg in eg for pg in pref_genres) else 0)
            + (2 if eg and eg in (booked_genres | fav_genres) else 0)
            + (3 if el and any(pl in el for pl in pref_langs) else 0)
            + (3 if any(a.id in follows for a in e.artists) else 0)
            + (2 if any(a.id in fav_artists for a in e.artists) else 0)
            + (1 if e.venue_id in fav_venues else 0)
            + (2 if u.city and e.city and e.city.lower() == u.city.lower() else 0)
            + (2 if u.budget_max and float(e.base_price) <= float(u.budget_max) else 0)
            + (1 if e.trending else 0)
        )
        scored.append((s, e))
    scored.sort(key=lambda x: (-x[0], x[1].starts_at))
    return [e for _, e in scored]


def similar_events(target: Event, limit: int = 4):
    target_artists = {a.id for a in target.artists}
    tg = set((target.genre or "").lower().replace("/", " ").split())
    tl = set((target.language or "").lower().replace(",", " ").split())
    candidates = Event.query.filter(
        Event.id != target.id,
        Event.starts_at >= datetime.now(),
        Event.approval_status == "approved",
    ).all()
    scored = []
    for e in candidates:
        eg = set((e.genre or "").lower().replace("/", " ").split())
        el = set((e.language or "").lower().replace(",", " ").split())
        s = (
            (4 if target_artists & {a.id for a in e.artists} else 0)
            + (3 * len(tg & eg))
            + (2 * len(tl & el))
            + (2 if e.city == target.city else 0)
            + (1 if e.category == target.category else 0)
        )
        scored.append((s, e))
    scored.sort(key=lambda x: (-x[0], x[1].starts_at))
    return [e for _, e in scored[:limit]]


def create_notification(user_id: int, kind: str, title: str, message: str, event_id: int | None = None, dedupe_key: str | None = None):
    if dedupe_key:
        existing = Notification.query.filter_by(user_id=user_id, dedupe_key=dedupe_key).first()
        if existing:
            return existing
    n = Notification(
        user_id=user_id,
        kind=kind,
        title=title[:150],
        message=message[:255],
        event_id=event_id,
        dedupe_key=dedupe_key,
    )
    db.session.add(n)
    return n


def paginate_list(items: list, page: int, per_page: int):
    total = len(items)
    per_page = max(1, min(100, per_page))
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, pages))
    start = (page - 1) * per_page
    return {
        "items": items[start:start + per_page],
        "page": page,
        "per_page": per_page,
        "total": total,
        "pages": pages,
    }

import re
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify
from sqlalchemy import or_
from models import Event, Venue
from utils import CATEGORIES

bp = Blueprint("assistant", __name__, url_prefix="/api")
SYNONYMS = {
    "Music": ["concert", "gig", "band", "live music", "singing"],
    "Comedy": ["stand-up", "standup", "laugh"],
    "Festival": ["fest", "weekender", "lollapalooza", "weverse"],
}
GENRE_KEYWORDS = [
    ("Malayalam", ["malayalam", "kerala"]),
    ("Tamil", ["tamil", "kollywood", "chennai"]),
    ("Telugu", ["telugu", "tollywood", "hyderabad"]),
    ("Kannada", ["kannada", "sandalwood"]),
    ("Bollywood", ["bollywood", "hindi"]),
    ("K-pop", ["k-pop", "kpop", "korean"]),
    ("Rock", ["rock", "alt-rock", "alternative"]),
    ("Indie", ["indie", "acoustic", "unplugged"]),
    ("EDM", ["edm", "electronic", "dj", "techno", "house"]),
    ("Hip-Hop", ["hip-hop", "hiphop", "rap"]),
    ("Classical", ["classical", "carnatic", "hindustani", "instrumental", "orchestra"]),
    ("Jazz", ["jazz", "blues"]),
    ("Sufi", ["sufi", "fusion", "qawwali"]),
    ("College", ["college", "campus"]),
]


@bp.post("/assistant")
def assistant():
    """Natural-language event search using structured DB filtering across category, genre, language, city, budget & date."""
    msg = ((request.get_json(silent=True) or {}).get("message") or "").lower()
    q = Event.query.filter(Event.starts_at >= datetime.now(), Event.approval_status == "approved")
    notes = []

    cat = next((c for c in CATEGORIES if c.lower() in msg or any(s in msg for s in SYNONYMS.get(c, []))), None)
    if cat:
        q = q.filter(Event.category == cat)
        notes.append(cat)

    for label, kws in GENRE_KEYWORDS:
        if any(k in msg for k in kws):
            like = f"%{label}%"
            q = q.filter(or_(Event.genre.like(like), Event.language.like(like), Event.title.like(like)))
            notes.append(label)
            break

    cities = [c for (c,) in Venue.query.with_entities(Venue.city).distinct() if c]
    city = next((c for c in cities if c.lower() in msg), None)
    if city:
        q = q.filter(Event.city == city)
        notes.append(city)

    m = re.search(r"(?:under|below|less than|within|upto|up to|max)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)", msg)
    if m:
        budget = int(m.group(1).replace(",", ""))
        q = q.filter(Event.base_price <= budget)
        notes.append(f"under ₹{budget:,}")

    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    monday = today + timedelta(days=7 - today.weekday())
    if "weekend" in msg:
        start = today if today.weekday() >= 5 else monday - timedelta(days=2)
        q = q.filter(Event.starts_at >= start, Event.starts_at < monday)
        notes.append("this weekend")
    elif "today" in msg:
        q = q.filter(Event.starts_at >= today, Event.starts_at < today + timedelta(days=1))
        notes.append("today")
    elif "tomorrow" in msg:
        q = q.filter(Event.starts_at >= today + timedelta(days=1), Event.starts_at < today + timedelta(days=2))
        notes.append("tomorrow")
    elif "week" in msg:
        q = q.filter(Event.starts_at < monday)
        notes.append("this week")
    elif "month" in msg:
        q = q.filter(Event.starts_at < today + timedelta(days=31))
        notes.append("this month")

    events = q.order_by(Event.starts_at).limit(6).all()
    reply = (
        f"I found {len(events)} event(s) ({', '.join(notes) or 'all upcoming'})."
        if events
        else "No matching events. Try a different genre, city, budget or date."
    )
    return jsonify(reply=reply, events=[e.to_dict() for e in events])

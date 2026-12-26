from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db

event_artists = db.Table(
    "event_artists",
    db.Column("event_id", db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), primary_key=True),
    db.Column("artist_id", db.Integer, db.ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True),
)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="user")  # user | organizer | admin
    city = db.Column(db.String(60), default="Kochi")
    interests = db.Column(db.String(255), default="")  # comma separated categories
    preferred_genres = db.Column(db.String(255), default="")
    preferred_languages = db.Column(db.String(255), default="")
    budget_max = db.Column(db.Integer, nullable=True)
    organizer_verified = db.Column(db.Boolean, default=False, nullable=False)
    organizer_org_name = db.Column(db.String(150), nullable=True)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    bookings = db.relationship("Booking", backref="user", cascade="all, delete-orphan")

    def set_password(self, p): self.password_hash = generate_password_hash(p)
    def check_password(self, p): return check_password_hash(self.password_hash, p)

    def to_dict(self):
        return dict(
            id=self.id,
            name=self.name,
            email=self.email,
            role=self.role,
            city=self.city,
            interests=[i for i in (self.interests or "").split(",") if i],
            preferred_genres=[g for g in (self.preferred_genres or "").split(",") if g],
            preferred_languages=[l for l in (self.preferred_languages or "").split(",") if l],
            budget_max=self.budget_max,
            organizer_verified=bool(self.organizer_verified),
            organizer_org_name=self.organizer_org_name,
            is_demo=bool(self.is_demo),
        )


class Artist(db.Model):
    __tablename__ = "artists"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    genre = db.Column(db.String(80))
    bio = db.Column(db.Text)
    image_url = db.Column(db.String(255))
    popular_songs = db.Column(db.Text, default="")

    def to_dict(self):
        return dict(
            id=self.id,
            name=self.name,
            genre=self.genre,
            bio=self.bio,
            image_url=self.image_url,
            songs=[s for s in (self.popular_songs or "").split(",") if s],
        )


class Venue(db.Model):
    __tablename__ = "venues"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    city = db.Column(db.String(60), nullable=False, index=True)
    address = db.Column(db.String(255))
    capacity = db.Column(db.Integer, default=80)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    facilities = db.Column(db.String(255), default="")
    image_url = db.Column(db.String(255))

    def to_dict(self):
        return dict(
            id=self.id,
            name=self.name,
            city=self.city,
            address=self.address,
            capacity=self.capacity,
            latitude=self.latitude,
            longitude=self.longitude,
            image_url=self.image_url,
            facilities=[f for f in (self.facilities or "").split(",") if f],
        )


class Event(db.Model):
    __tablename__ = "events"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(40), nullable=False, index=True)
    genre = db.Column(db.String(80), nullable=True, index=True)
    language = db.Column(db.String(80), nullable=True, index=True)
    description = db.Column(db.Text)
    poster_url = db.Column(db.String(255))
    city = db.Column(db.String(60), index=True)
    starts_at = db.Column(db.DateTime, nullable=False, index=True)
    base_price = db.Column(db.Numeric(10, 2), nullable=False)
    capacity = db.Column(db.Integer, default=80)
    trending = db.Column(db.Boolean, default=False)
    approval_status = db.Column(db.String(20), default="approved", nullable=False, index=True)  # pending | approved | rejected | cancelled
    rejection_reason = db.Column(db.String(255), nullable=True)
    view_count = db.Column(db.Integer, default=0, nullable=False)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    venue_id = db.Column(db.Integer, db.ForeignKey("venues.id"))
    organizer_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    venue = db.relationship("Venue")
    organizer = db.relationship("User", foreign_keys=[organizer_id])
    artists = db.relationship("Artist", secondary=event_artists, backref="events")
    bookings = db.relationship("Booking", backref="event", cascade="all, delete-orphan")
    reviews = db.relationship("Review", backref="event", cascade="all, delete-orphan")
    ticket_tiers = db.relationship(
        "EventTicketTier", backref="event", cascade="all, delete-orphan", order_by="EventTicketTier.sort_order"
    )

    def sold(self):
        return sum(
            b.quantity
            for b in self.bookings
            if b.status == "confirmed" and not (b.is_demo or (b.user and b.user.is_demo))
        )

    def available_seats(self):
        cap = int(self.capacity or 0)
        return max(0, cap - self.sold())

    def booking_status(self):
        if self.approval_status == "cancelled":
            return "Cancelled"
        if self.approval_status != "approved":
            return self.approval_status.title()
        if self.starts_at < datetime.now():
            return "Ended"
        avail = self.available_seats()
        if avail <= 0:
            return "Sold Out"
        if avail <= max(5, int((self.capacity or 80) * 0.15)):
            return "Limited"
        return "Open"

    def rating(self):
        genuine = [r for r in self.reviews if not (r.is_demo or (r.user and r.user.is_demo))]
        if not genuine:
            return None
        return round(sum((r.organisation + r.venue_rating + r.sound) / 3 for r in genuine) / len(genuine), 1)

    def tier_sold(self, tier_name):
        return sum(
            b.quantity
            for b in self.bookings
            if b.status == "confirmed"
            and not (b.is_demo or (b.user and b.user.is_demo))
            and tier_name in (b.category or "").split("/")
        )

    def to_dict(self):
        avail = self.available_seats()
        tiers = [t.to_dict(self.tier_sold(t.name)) for t in self.ticket_tiers] if self.ticket_tiers else []
        return dict(
            id=self.id,
            title=self.title,
            category=self.category,
            genre=self.genre,
            language=self.language,
            description=self.description,
            poster_url=self.poster_url,
            city=self.city,
            starts_at=self.starts_at.isoformat(),
            base_price=float(self.base_price),
            capacity=self.capacity,
            available_seats=avail,
            booking_status=self.booking_status(),
            approval_status=self.approval_status,
            rejection_reason=self.rejection_reason,
            view_count=int(self.view_count or 0),
            is_demo=bool(self.is_demo),
            trending=bool(self.trending),
            rating=self.rating(),
            organizer_id=self.organizer_id,
            organizer_verified=bool(self.organizer and self.organizer.organizer_verified),
            sold=self.sold(),
            tiers=tiers,
            venue=self.venue.to_dict() if self.venue else None,
            artists=[a.to_dict() for a in self.artists],
        )


class EventTicketTier(db.Model):
    __tablename__ = "event_ticket_tiers"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(40), nullable=False)  # General, Silver, Gold, Platinum, VIP (or Regular, Premium, VIP)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=20)
    row_range = db.Column(db.String(20), default="")
    sort_order = db.Column(db.Integer, default=0)
    __table_args__ = (db.UniqueConstraint("event_id", "name", name="uq_event_tier_name"),)

    def to_dict(self, sold=0):
        return dict(
            id=self.id,
            name=self.name,
            price=float(self.price),
            capacity=self.capacity,
            available=max(0, int(self.capacity) - int(sold)),
            row_range=self.row_range or "",
            sort_order=self.sort_order,
        )


class Booking(db.Model):
    __tablename__ = "bookings"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False, index=True)
    category = db.Column(db.String(60))
    quantity = db.Column(db.Integer, default=1)
    subtotal = db.Column(db.Numeric(10, 2), nullable=True)
    discount_amount = db.Column(db.Numeric(10, 2), default=0)
    coupon_code = db.Column(db.String(40), nullable=True)
    total = db.Column(db.Numeric(10, 2))
    status = db.Column(db.String(25), default="confirmed")  # pending | confirmed | failed | cancelled | refunded
    payment_status = db.Column(db.String(25), default="paid")  # pending | paid | failed | refunded
    payment_ref = db.Column(db.String(80))
    razorpay_order_id = db.Column(db.String(80), nullable=True, index=True)
    razorpay_payment_id = db.Column(db.String(80), nullable=True)
    idempotency_key = db.Column(db.String(80), unique=True, nullable=True)
    seat_labels_snapshot = db.Column(db.String(255), nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    refund_status = db.Column(db.String(25), nullable=True)
    refund_amount = db.Column(db.Numeric(10, 2), nullable=True)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    seats = db.relationship("BookingSeat", backref="booking", cascade="all, delete-orphan")
    ticket = db.relationship("Ticket", backref="booking", uselist=False, cascade="all, delete-orphan")
    payments = db.relationship("Payment", backref="booking", cascade="all, delete-orphan")
    refund_request = db.relationship("RefundRequest", backref="booking", uselist=False, cascade="all, delete-orphan")

    def seat_list(self):
        if self.seats:
            return [s.label for s in self.seats]
        if self.seat_labels_snapshot:
            return [x for x in self.seat_labels_snapshot.split(",") if x]
        return []

    def to_dict(self):
        demo = bool(self.is_demo or (self.user and self.user.is_demo))
        return dict(
            id=self.id,
            code=self.code,
            category=self.category,
            quantity=self.quantity,
            subtotal=float(self.subtotal if self.subtotal is not None else self.total),
            discount_amount=float(self.discount_amount or 0),
            coupon_code=self.coupon_code,
            total=float(self.total),
            status=self.status,
            payment_status=self.payment_status or "paid",
            razorpay_order_id=self.razorpay_order_id,
            cancelled_at=self.cancelled_at.isoformat() if self.cancelled_at else None,
            refund_status=self.refund_status or (self.refund_request.status if self.refund_request else None),
            refund_amount=float(self.refund_amount) if self.refund_amount is not None else None,
            created_at=self.created_at.isoformat(),
            seats=self.seat_list(),
            user=self.user.name,
            event=self.event.to_dict(),
            ticket_code=self.ticket.code if self.ticket else None,
            ticket_status=self.ticket.state() if self.ticket else None,
            is_demo=demo,
        )


class BookingSeat(db.Model):
    __tablename__ = "booking_seats"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    label = db.Column(db.String(5), nullable=False)
    price = db.Column(db.Numeric(10, 2))
    __table_args__ = (db.UniqueConstraint("event_id", "label", name="uq_event_seat"),)


class SeatLock(db.Model):
    __tablename__ = "seat_locks"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    seat_label = db.Column(db.String(5), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    __table_args__ = (db.UniqueConstraint("event_id", "seat_label", name="uq_event_seat_lock"),)


class Payment(db.Model):
    __tablename__ = "payments"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    gateway = db.Column(db.String(30), default="razorpay")
    order_id = db.Column(db.String(80), nullable=False, index=True)
    payment_id = db.Column(db.String(80), nullable=True)
    signature = db.Column(db.String(128), nullable=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    currency = db.Column(db.String(10), default="INR")
    status = db.Column(db.String(20), default="created")  # created | paid | failed | cancelled | refunded
    failure_reason = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    def to_dict(self):
        return dict(
            id=self.id,
            booking_id=self.booking_id,
            gateway=self.gateway,
            order_id=self.order_id,
            payment_id=self.payment_id,
            amount=float(self.amount),
            currency=self.currency,
            status=self.status,
            failure_reason=self.failure_reason,
            created_at=self.created_at.isoformat(),
        )


class Ticket(db.Model):
    __tablename__ = "tickets"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(30), unique=True, nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    status = db.Column(db.String(20), default="valid")  # valid | used | cancelled | pending
    checked_in_at = db.Column(db.DateTime)

    def state(self):
        if self.status != "valid":
            return self.status
        return "expired" if self.booking.event.starts_at + timedelta(days=1) < datetime.now() else "valid"

    def to_dict(self, qr=False):
        from utils import qr_data_url
        b = self.booking
        demo = bool(b.is_demo or (b.user and b.user.is_demo))
        d = dict(
            id=self.id,
            code=self.code,
            status=self.state(),
            booking_code=b.code,
            category=b.category,
            quantity=b.quantity,
            seats=b.seat_list(),
            total=float(b.total),
            payment_status=b.payment_status or "paid",
            event=b.event.to_dict(),
            holder=b.user.name,
            is_demo=demo,
            checked_in_at=self.checked_in_at.isoformat() if self.checked_in_at else None,
        )
        if qr:
            d["qr"] = qr_data_url(self.code)
        return d


class Review(db.Model):
    __tablename__ = "reviews"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    organisation = db.Column(db.Integer, default=5)
    venue_rating = db.Column(db.Integer, default=5)
    sound = db.Column(db.Integer, default=5)
    comment = db.Column(db.Text)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    user = db.relationship("User")
    __table_args__ = (db.UniqueConstraint("user_id", "event_id", name="uq_user_event_review"),)

    def to_dict(self):
        demo = bool(self.is_demo or (self.user and self.user.is_demo))
        return dict(
            id=self.id,
            user=self.user.name,
            event_id=self.event_id,
            event=self.event.title,
            organisation=self.organisation,
            venue_rating=self.venue_rating,
            sound=self.sound,
            overall=round((self.organisation + self.venue_rating + self.sound) / 3, 1),
            comment=self.comment,
            created_at=self.created_at.isoformat(),
            is_demo=demo,
        )


class Favorite(db.Model):
    __tablename__ = "favorites"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind = db.Column(db.String(10), nullable=False)  # event | artist | venue
    ref_id = db.Column(db.Integer, nullable=False)
    __table_args__ = (db.UniqueConstraint("user_id", "kind", "ref_id", name="uq_fav"),)


class Follow(db.Model):
    __tablename__ = "follows"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    artist_id = db.Column(db.Integer, db.ForeignKey("artists.id", ondelete="CASCADE"), nullable=False)
    __table_args__ = (db.UniqueConstraint("user_id", "artist_id", name="uq_follow"),)


class EventView(db.Model):
    __tablename__ = "event_views"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    viewed_at = db.Column(db.DateTime, default=datetime.now, nullable=False, index=True)
    event = db.relationship("Event")
    __table_args__ = (db.UniqueConstraint("user_id", "event_id", name="uq_user_event_view"),)


class Coupon(db.Model):
    __tablename__ = "coupons"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    discount_type = db.Column(db.String(15), nullable=False, default="percent")  # percent | fixed
    value = db.Column(db.Numeric(10, 2), nullable=False)
    min_amount = db.Column(db.Numeric(10, 2), default=0)
    max_discount = db.Column(db.Numeric(10, 2), nullable=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="SET NULL"), nullable=True)
    usage_limit = db.Column(db.Integer, default=100)
    used_count = db.Column(db.Integer, default=0)
    per_user_limit = db.Column(db.Integer, default=1)
    expires_at = db.Column(db.DateTime, nullable=True)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self):
        return dict(
            id=self.id,
            code=self.code,
            discount_type=self.discount_type,
            value=float(self.value),
            min_amount=float(self.min_amount or 0),
            max_discount=float(self.max_discount) if self.max_discount is not None else None,
            event_id=self.event_id,
            usage_limit=self.usage_limit,
            used_count=self.used_count,
            per_user_limit=self.per_user_limit,
            expires_at=self.expires_at.isoformat() if self.expires_at else None,
            active=bool(self.active),
        )


class CouponRedemption(db.Model):
    __tablename__ = "coupon_redemptions"
    id = db.Column(db.Integer, primary_key=True)
    coupon_id = db.Column(db.Integer, db.ForeignKey("coupons.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False)
    discount_applied = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)


class WaitlistEntry(db.Model):
    __tablename__ = "waitlist_entries"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tier_name = db.Column(db.String(40), default="General")
    quantity = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default="waiting")  # waiting | offered | accepted | declined | expired
    offer_expires_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    event = db.relationship("Event")
    user = db.relationship("User")

    def to_dict(self):
        return dict(
            id=self.id,
            event_id=self.event_id,
            event_title=self.event.title if self.event else None,
            tier_name=self.tier_name,
            quantity=self.quantity,
            status=self.status,
            offer_expires_at=self.offer_expires_at.isoformat() if self.offer_expires_at else None,
            created_at=self.created_at.isoformat(),
        )


class RefundRequest(db.Model):
    __tablename__ = "refund_requests"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reason = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(20), default="pending")  # pending | processed | rejected
    refund_amount = db.Column(db.Numeric(10, 2), nullable=False)
    gateway_refund_id = db.Column(db.String(80), nullable=True)
    admin_note = db.Column(db.String(255), nullable=True)
    reviewed_by = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    resolved_at = db.Column(db.DateTime, nullable=True)
    user = db.relationship("User")

    def to_dict(self):
        b = self.booking
        return dict(
            id=self.id,
            booking_id=self.booking_id,
            booking_code=b.code if b else None,
            event_id=b.event_id if b else None,
            event_title=b.event.title if b and b.event else None,
            user_name=self.user.name if self.user else None,
            user_email=self.user.email if self.user else None,
            reason=self.reason,
            status=self.status,
            refund_amount=float(self.refund_amount),
            gateway_refund_id=self.gateway_refund_id,
            admin_note=self.admin_note,
            created_at=self.created_at.isoformat(),
            resolved_at=self.resolved_at.isoformat() if self.resolved_at else None,
        )


class Notification(db.Model):
    __tablename__ = "notifications"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(30), default="info")
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    event_id = db.Column(db.Integer, nullable=True)
    dedupe_key = db.Column(db.String(120), nullable=True)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    __table_args__ = (db.UniqueConstraint("user_id", "dedupe_key", name="uq_user_notif_dedupe"),)

    def to_dict(self):
        return dict(
            id=self.id,
            kind=self.kind,
            title=self.title,
            message=self.message,
            event_id=self.event_id,
            is_read=bool(self.is_read),
            created_at=self.created_at.isoformat(),
        )

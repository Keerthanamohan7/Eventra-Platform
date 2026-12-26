from sqlalchemy import inspect, text
from extensions import db

COLUMN_MIGRATIONS = {
    "users": [
        ("preferred_genres", "VARCHAR(255) DEFAULT ''"),
        ("preferred_languages", "VARCHAR(255) DEFAULT ''"),
        ("budget_max", "INT NULL"),
        ("organizer_verified", "TINYINT(1) NOT NULL DEFAULT 0"),
        ("organizer_org_name", "VARCHAR(150) NULL"),
        ("is_demo", "TINYINT(1) NOT NULL DEFAULT 0"),
    ],
    "events": [
        ("genre", "VARCHAR(80) NULL"),
        ("language", "VARCHAR(80) NULL"),
        ("approval_status", "VARCHAR(20) NOT NULL DEFAULT 'approved'"),
        ("rejection_reason", "VARCHAR(255) NULL"),
        ("view_count", "INT NOT NULL DEFAULT 0"),
        ("is_demo", "TINYINT(1) NOT NULL DEFAULT 0"),
    ],
    "bookings": [
        ("subtotal", "DECIMAL(10,2) NULL"),
        ("discount_amount", "DECIMAL(10,2) NOT NULL DEFAULT 0.00"),
        ("coupon_code", "VARCHAR(40) NULL"),
        ("payment_status", "VARCHAR(25) NOT NULL DEFAULT 'paid'"),
        ("razorpay_order_id", "VARCHAR(80) NULL"),
        ("razorpay_payment_id", "VARCHAR(80) NULL"),
        ("idempotency_key", "VARCHAR(80) NULL"),
        ("seat_labels_snapshot", "VARCHAR(255) NULL"),
        ("cancelled_at", "DATETIME NULL"),
        ("refund_status", "VARCHAR(25) NULL"),
        ("refund_amount", "DECIMAL(10,2) NULL"),
        ("is_demo", "TINYINT(1) NOT NULL DEFAULT 0"),
    ],
    "reviews": [
        ("is_demo", "TINYINT(1) NOT NULL DEFAULT 0"),
    ],
}

INDEX_MIGRATIONS = {
    "artists": [("ix_artists_name", "name")],
    "venues": [("ix_venues_city", "city")],
    "events": [
        ("ix_events_starts_at", "starts_at"),
        ("ix_events_category", "category"),
        ("ix_events_city", "city"),
        ("ix_events_genre", "genre"),
        ("ix_events_language", "language"),
        ("ix_events_approval_status", "approval_status"),
    ],
    "bookings": [
        ("ix_bookings_razorpay_order_id", "razorpay_order_id"),
        ("uq_bookings_idempotency_key", "idempotency_key"),
    ],
    "seat_locks": [("ix_seat_locks_expires_at", "expires_at")],
    "event_views": [("ix_event_views_viewed_at", "viewed_at")],
}


def run_safe_migrations():
    """Apply additive schema migrations & indexes safely without touching existing data."""
    import models  # noqa: F401
    db.create_all()

    insp = inspect(db.engine)
    dialect = db.engine.dialect.name

    for table, cols in COLUMN_MIGRATIONS.items():
        if not insp.has_table(table):
            continue
        existing = {c["name"] for c in insp.get_columns(table)}
        for col, ddl in cols:
            if col not in existing:
                if dialect == "sqlite" and "TINYINT(1)" in ddl:
                    ddl_exec = ddl.replace("TINYINT(1)", "BOOLEAN")
                else:
                    ddl_exec = ddl
                db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl_exec}"))

    db.session.commit()

    insp = inspect(db.engine)
    for table, idx_defs in INDEX_MIGRATIONS.items():
        if not insp.has_table(table):
            continue
        existing_idx = {i["name"] for i in insp.get_indexes(table)}
        existing_cols = {tuple(i["column_names"]) for i in insp.get_indexes(table)}
        for idx_name, col_expr in idx_defs:
            col_tuple = tuple(c.strip() for c in col_expr.split(","))
            if idx_name not in existing_idx and col_tuple not in existing_cols:
                unique = "UNIQUE " if idx_name.startswith("uq_") else ""
                db.session.execute(text(f"CREATE {unique}INDEX {idx_name} ON {table} ({col_expr})"))

    # Preserve demo flags on existing demo seed records
    db.session.execute(text("UPDATE users SET is_demo = 1 WHERE LOWER(email) = 'user@demo.com'"))
    db.session.execute(text("UPDATE users SET organizer_verified = 1 WHERE LOWER(email) = 'org@demo.com'"))
    if dialect == "mysql":
        db.session.execute(text("UPDATE bookings b JOIN users u ON b.user_id = u.id SET b.is_demo = 1 WHERE u.is_demo = 1"))
        db.session.execute(text("UPDATE reviews r JOIN users u ON r.user_id = u.id SET r.is_demo = 1 WHERE u.is_demo = 1"))
    db.session.commit()

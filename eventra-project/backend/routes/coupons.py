from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from extensions import db
from models import Coupon, CouponRedemption
from utils import current_user, roles_required

bp = Blueprint("coupons", __name__, url_prefix="/api/coupons")


def evaluate_coupon(code: str, user_id: int, event_id: int, subtotal: float):
    c = Coupon.query.filter_by(code=(code or "").strip().upper()).first()
    if not c or not c.active:
        return None, 0.0, "Invalid or inactive coupon code"
    if c.expires_at and c.expires_at < datetime.now():
        return None, 0.0, "This coupon has expired"
    if c.event_id and c.event_id != event_id:
        return None, 0.0, "Coupon is not valid for this event"
    if c.used_count >= c.usage_limit:
        return None, 0.0, "Coupon usage limit reached"
    user_uses = CouponRedemption.query.filter_by(coupon_id=c.id, user_id=user_id).count()
    if user_uses >= c.per_user_limit:
        return None, 0.0, "You have already used this coupon"
    if subtotal < float(c.min_amount or 0):
        return None, 0.0, f"Minimum order of ₹{int(float(c.min_amount))} required for this coupon"

    if c.discount_type == "percent":
        disc = round(subtotal * (float(c.value) / 100.0), 2)
        if c.max_discount is not None:
            disc = min(disc, float(c.max_discount))
    else:
        disc = float(c.value)
    disc = min(disc, max(0.0, subtotal - 1.0)) if subtotal > 1 else 0.0
    return c, round(disc, 2), None


@bp.post("/validate")
@jwt_required()
def validate_coupon():
    u = current_user()
    d = request.get_json(silent=True) or {}
    code = (d.get("code") or "").strip().upper()
    event_id = int(d.get("event_id") or 0)
    try:
        subtotal = float(d.get("subtotal") or 0)
    except (TypeError, ValueError):
        return jsonify(error="Invalid subtotal"), 400
    if not code or subtotal <= 0:
        return jsonify(error="Coupon code and positive subtotal required"), 400

    c, disc, err = evaluate_coupon(code, u.id, event_id, subtotal)
    if err:
        return jsonify(error=err), 400
    return jsonify(
        valid=True,
        code=c.code,
        discount_type=c.discount_type,
        value=float(c.value),
        discount_amount=disc,
        final_total=round(subtotal - disc, 2),
    )


@bp.get("")
@roles_required("organizer", "admin")
def list_coupons():
    return jsonify([c.to_dict() for c in Coupon.query.order_by(Coupon.id.desc()).all()])


@bp.post("")
@roles_required("organizer", "admin")
def create_coupon():
    d = request.get_json(silent=True) or {}
    code = (d.get("code") or "").strip().upper()
    if not code or d.get("value") is None:
        return jsonify(error="code and value are required"), 400
    if Coupon.query.filter_by(code=code).first():
        return jsonify(error="Coupon code already exists"), 409
    dtype = d.get("discount_type", "percent")
    if dtype not in ("percent", "fixed"):
        return jsonify(error="discount_type must be percent or fixed"), 400
    exp = None
    if d.get("expires_at"):
        try:
            exp = datetime.fromisoformat(d["expires_at"])
        except ValueError:
            return jsonify(error="Invalid expires_at format"), 400
    c = Coupon(
        code=code,
        discount_type=dtype,
        value=float(d["value"]),
        min_amount=float(d.get("min_amount") or 0),
        max_discount=float(d["max_discount"]) if d.get("max_discount") not in (None, "") else None,
        event_id=int(d["event_id"]) if d.get("event_id") else None,
        usage_limit=int(d.get("usage_limit") or 100),
        per_user_limit=int(d.get("per_user_limit") or 1),
        expires_at=exp,
        active=bool(d.get("active", True)),
    )
    db.session.add(c)
    db.session.commit()
    return jsonify(c.to_dict()), 201


@bp.delete("/<int:cid>")
@roles_required("admin")
def delete_coupon(cid):
    c = db.get_or_404(Coupon, cid)
    db.session.delete(c)
    db.session.commit()
    return jsonify(ok=True)

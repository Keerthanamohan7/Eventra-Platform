from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required
from sqlalchemy import or_, func
from extensions import db
from models import User
from utils import current_user, demo_forbidden, rate_limit

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def token_response(u, code=200):
    return jsonify(token=create_access_token(identity=str(u.id)), user=u.to_dict()), code


@bp.post("/register")
@rate_limit(15, 60)
def register():
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or d.get("username") or "").strip()
    email = (d.get("email") or "").strip().lower()
    password = d.get("password", "")

    if not name or "@" not in email or len(password) < 6:
        return jsonify(error="Valid name/username, valid email, and a 6+ character password are required"), 400

    if User.query.filter(func.lower(User.email) == email).first():
        return jsonify(error="An account with this email already exists. Please sign in."), 409

    if User.query.filter(func.lower(User.name) == name.lower()).first():
        return jsonify(error="This username is already taken. Please choose another."), 409

    role = d.get("role") if d.get("role") in ("user", "organizer") else "user"
    u = User(
        name=name,
        email=email,
        role=role,
        organizer_org_name=(d.get("organizer_org_name") or "").strip() or None,
    )
    u.set_password(password)
    db.session.add(u)
    db.session.commit()
    return token_response(u, 201)


@bp.post("/login")
@rate_limit(20, 60)
def login():
    d = request.get_json(silent=True) or {}
    identifier = (d.get("email") or d.get("username") or "").strip()
    password = d.get("password", "")

    if not identifier or not password:
        return jsonify(error="Please provide your email or username, and password"), 400

    u = User.query.filter(
        or_(func.lower(User.email) == identifier.lower(), func.lower(User.name) == identifier.lower())
    ).first()

    if not u or not u.check_password(password):
        return jsonify(error="Invalid email/username or password. Please check your credentials."), 401

    return token_response(u)


@bp.get("/me")
@jwt_required()
def me():
    u = current_user()
    if not u:
        return jsonify(error="User not found"), 404
    return jsonify(u.to_dict())


@bp.put("/me")
@jwt_required()
def update_me():
    u = current_user()
    d = request.get_json(silent=True) or {}
    err = demo_forbidden(u, "modify profile settings")
    if err:
        return err
    if "name" in d and str(d["name"]).strip():
        u.name = str(d["name"]).strip()[:100]
    if "city" in d:
        u.city = str(d["city"]).strip()[:60]
    if "interests" in d and isinstance(d["interests"], list):
        u.interests = ",".join(str(x).strip() for x in d["interests"] if str(x).strip())
    if "preferred_genres" in d and isinstance(d["preferred_genres"], list):
        u.preferred_genres = ",".join(str(x).strip() for x in d["preferred_genres"] if str(x).strip())
    if "preferred_languages" in d and isinstance(d["preferred_languages"], list):
        u.preferred_languages = ",".join(str(x).strip() for x in d["preferred_languages"] if str(x).strip())
    if "budget_max" in d:
        try:
            u.budget_max = int(d["budget_max"]) if d["budget_max"] not in (None, "") else None
        except (TypeError, ValueError):
            return jsonify(error="budget_max must be a number"), 400
    if "organizer_org_name" in d:
        u.organizer_org_name = str(d["organizer_org_name"]).strip()[:150] or None
    db.session.commit()
    return jsonify(u.to_dict())

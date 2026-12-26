import os
import logging
from logging.handlers import RotatingFileHandler
from flask import Flask, send_from_directory, jsonify
from flask_cors import CORS
from sqlalchemy import text
from werkzeug.exceptions import HTTPException
from config import get_config, validate_runtime_config
from extensions import db, jwt
from migrations import run_safe_migrations


def _setup_logging(app: Flask):
    log_dir = app.config.get("LOG_DIR") or os.path.join(os.path.dirname(__file__), "logs")
    os.makedirs(log_dir, exist_ok=True)
    if not any(isinstance(h, RotatingFileHandler) for h in app.logger.handlers):
        handler = RotatingFileHandler(os.path.join(log_dir, "eventra.log"), maxBytes=1_000_000, backupCount=3)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        handler.setLevel(logging.INFO)
        app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)


def create_app(config_override: dict | None = None):
    app = Flask(__name__)
    app.config.from_object(get_config())
    if config_override:
        app.config.update(config_override)
    validate_runtime_config(app)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    _setup_logging(app)

    CORS(app, resources={r"/api/*": {"origins": app.config.get("CORS_ORIGINS", "*")}, r"/uploads/*": {"origins": "*"}})
    db.init_app(app)
    jwt.init_app(app)

    from routes import auth, events, bookings, social, organizer, admin, assistant, payments, coupons, waitlist
    for m in (auth, events, bookings, social, organizer, admin, assistant, payments, coupons, waitlist):
        app.register_blueprint(m.bp)

    @app.get("/uploads/<path:name>")
    def uploads(name):
        return send_from_directory(app.config["UPLOAD_FOLDER"], name)

    @app.get("/api/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify(status="ok", database="connected", env=app.config.get("APP_ENV"))
        except Exception as exc:
            app.logger.error("Health check DB failure: %s", exc)
            return jsonify(status="error", database="disconnected"), 503

    @app.errorhandler(HTTPException)
    def handle_http_error(e: HTTPException):
        return jsonify(error=e.description or "Request error", code=e.code), e.code

    @app.errorhandler(413)
    def handle_large_upload(e):
        return jsonify(error="Uploaded file exceeds 5 MB limit"), 413

    @app.errorhandler(Exception)
    def handle_unexpected_error(e: Exception):
        app.logger.exception("Unhandled server exception: %s", e)
        return jsonify(error="Internal server error"), 500

    with app.app_context():
        run_safe_migrations()

    @app.cli.command("seed")
    def seed_cmd():
        from seed import run
        run()
        print("Database seeded.")

    @app.cli.command("seed-concerts")
    def seed_concerts_cmd():
        from seed_concerts import run_concerts
        added = run_concerts()
        print(f"Concerts seed complete: {added} new concert(s) added.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config.get("DEBUG", True), port=5000)

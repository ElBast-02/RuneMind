import sys
from pathlib import Path

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

# Support direct script execution from a source checkout.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "backend"

from .config import PROJECT_ROOT, configure_app
from .extensions import db, login_manager
from .management import register_commands
from .models import User
from .routes import account, auth, bosses, characters, equipment, pages
from .security import csrf_token, wants_html
from .services import login_sessions
from .services.pictures import picture_url


@login_manager.user_loader
def load_user(user_id):
    try:
        identifier, _, version = user_id.partition(":")
        user = db.session.get(User, int(identifier))
        if (user and version == str(user.session_version) and user.verification_status != "pending"
                and login_sessions.valid(user.id)):
            return user
        session.clear()
        return None
    except (ValueError, TypeError):
        return None


@login_manager.unauthorized_handler
def unauthorized():
    if not request.path.startswith("/api/") and wants_html():
        return redirect(url_for("pages.login_page"))
    return jsonify({
        "error": "Authentication required. Please log in."
    }), 401


def create_app(config=None):
    app = Flask(__name__, instance_path=str(PROJECT_ROOT / "instance"))
    configure_app(app, config)

    db.init_app(app)
    login_manager.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(account.bp)
    register_commands(app)
    app.register_blueprint(characters.bp)
    app.register_blueprint(equipment.bp)
    app.register_blueprint(bosses.bp)
    app.register_blueprint(pages.bp)
    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.globals["picture_url"] = picture_url

    @app.errorhandler(404)
    def missing(error):
        # The same answer for a wrong address and a private one, so it does not reveal what exists.
        if request.path.startswith("/api/") or not wants_html():
            return jsonify(error="Not found."), 404
        return render_template("missing.html"), 404

    @app.after_request
    def secure_response(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    if app.testing and app.config["CREATE_TEST_SCHEMA"]:
        with app.app_context():
            db.create_all()

    return app


if __name__ == "__main__":
    create_app().run()

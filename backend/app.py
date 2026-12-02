import sys
from pathlib import Path

from flask import Flask, jsonify

# Support direct script execution from a source checkout.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "backend"

from .config import PROJECT_ROOT, configure_app
from .extensions import db, login_manager
from .models import User
from .routes import auth, characters, pages


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (ValueError, TypeError):
        return None


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({
        "error": "Authentication required. Please log in."
    }), 401


def create_app(config=None):
    app = Flask(__name__, instance_path=str(PROJECT_ROOT / "instance"))
    configure_app(app, config)

    db.init_app(app)
    login_manager.init_app(app)
    app.register_blueprint(auth.bp)
    app.register_blueprint(characters.bp)
    app.register_blueprint(pages.bp)

    with app.app_context():
        db.create_all()

    return app


if __name__ == "__main__":
    create_app().run()

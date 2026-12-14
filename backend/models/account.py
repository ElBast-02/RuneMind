from ..extensions import db


class PasswordReset(db.Model):
    __tablename__ = "password_resets"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    digest = db.Column(db.String(64), unique=True, nullable=False)
    expires_at = db.Column(db.BigInteger, nullable=False)


class Activity(db.Model):
    __tablename__ = "activity_events"
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    # The subject controls visibility. Failed attempts by unknown actors stay admin-only.
    subject_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    event_type = db.Column(db.String(40), nullable=False)
    resource_type = db.Column(db.String(20), nullable=False)
    resource_id = db.Column(db.Integer)
    success = db.Column(db.Boolean, nullable=False)

class LoginSession(db.Model):
    __tablename__ = "login_sessions"
    digest = db.Column(db.String(64), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = db.Column(db.BigInteger, nullable=False)

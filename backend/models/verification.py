from ..extensions import db


class VerificationChallenge(db.Model):
    __tablename__ = "verification_challenges"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    digest = db.Column(db.String(64), nullable=False)
    issued_at = db.Column(db.BigInteger, nullable=False)
    attempts = db.Column(db.Integer, nullable=False)


class AuthRateLimit(db.Model):
    __tablename__ = "auth_rate_limits"

    key = db.Column(db.String(64), primary_key=True)
    expires_at = db.Column(db.BigInteger, nullable=False)
    count = db.Column(db.Integer, nullable=False)

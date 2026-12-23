import hmac
import secrets
import time

from flask import current_app

from ..extensions import db
from ..models.verification import VerificationChallenge
from .email import send_verification

CODE_TTL = 300
RESEND_DELAY = 60
MAX_ATTEMPTS = 5


def now():
    return int(time.time())


def digest(user_id, email, code):
    # The address is part of the hash, so a code only works for the address it was sent to.
    return hmac.digest(
        current_app.secret_key.encode(), f"verification:{user_id}:{email}:{code}".encode(), "sha256"
    ).hex()


def issue_code(user, email, challenge=None):
    code = f"{secrets.randbelow(1_000_000):06d}"
    while challenge is not None and hmac.compare_digest(challenge.digest, digest(user.id, email, code)):
        code = f"{secrets.randbelow(1_000_000):06d}"
    if challenge is None:
        challenge = VerificationChallenge(user_id=user.id)
        db.session.add(challenge)
    challenge.digest = digest(user.id, email, code)
    challenge.issued_at = now()
    challenge.attempts = 0
    send_verification(email, code)


def check_code(challenge, email, code):
    if challenge is None or now() >= challenge.issued_at + CODE_TTL:
        return "Code expired. Request a new code.", 400
    if challenge.attempts >= MAX_ATTEMPTS:
        return "Too many incorrect attempts. Request a new code.", 429
    if not hmac.compare_digest(challenge.digest, digest(challenge.user_id, email, code)):
        challenge.attempts += 1
        if challenge.attempts == MAX_ATTEMPTS:
            return "Too many incorrect attempts. Request a new code.", 429
        return "Incorrect verification code.", 400
    return None

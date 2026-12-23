from ..extensions import db
from ..models.account import Activity

EVENT_LABELS = {
    "registration": "Account registered",
    "verification": "Email verification",
    "login": "Sign-in attempt",
    "logout": "Signed out",
    "logout_all": "Signed out of all devices",
    "reset_request": "Password reset requested",
    "reset_complete": "Password reset completed",
    "password_change": "Password changed in settings",
    "email_change": "Email address change",
    "profile_update": "Username updated",
    "character_create": "Character created",
    "character_edit": "Character updated",
    "character_delete": "Character deleted",
    "character_activate": "Active character changed",
    "build_create": "Build created",
    "build_update": "Build updated",
    "build_delete": "Build deleted",
    "boss_record_create": "Boss fight recorded",
    "boss_record_edit": "Boss fight record updated",
    "boss_record_delete": "Boss fight record deleted",
    "boss_readiness": "Boss readiness rated",
    "admin_revoke": "Administrator role revoked through management CLI",
    "admin_promote": "Administrator role granted through management CLI",
}


def record(event, *, actor=None, subject=None, character=None, build=None, success=True):
    if subject is None:
        subject = actor
    db.session.add(Activity(
        event_type=event,
        actor_id=actor,
        subject_id=subject,
        resource_type="build" if build is not None else "character" if character is not None else "account",
        resource_id=build if build is not None else character if character is not None else subject,
        success=success,
    ))

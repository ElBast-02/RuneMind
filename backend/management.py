import click
from sqlalchemy import func, select

from .extensions import db
from .models import User
from .services.activity import record
from .services.login_sessions import revoke_all


def change_role(username, expect_id, role, event):
    matches = db.session.scalars(select(User).where(func.lower(User.username) == username.lower()).with_for_update()).all()
    if len(matches) != 1 or matches[0].username != username or matches[0].id != expect_id:
        raise click.ClickException("No unique exact username and account ID match.")
    user = matches[0]
    if role == "admin":
        matching_emails = db.session.scalar(select(func.count()).select_from(User).where(
            func.lower(User.email) == user.email.lower(),
        ))
        if user.verification_status != "verified" or matching_emails != 1:
            raise click.ClickException("Administrator provisioning requires a verified account with a unique email.")
    if user.role == role:
        click.echo("The verified account already has the requested role.")
        return
    user.role = role
    user.session_version += 1
    revoke_all(user.id)
    record(event, subject=user.id)
    db.session.commit()
    click.echo(f"Role set to {role} for {username} (account {expect_id}).")


def register_commands(app):
    @app.cli.command("check-admin-candidate")
    @click.argument("username")
    @click.option("--email", prompt=True, hide_input=True)
    def check_admin_candidate(username, email):
        """Check availability without outputting the submitted email."""
        username, email = username.strip(), email.strip()
        matches = db.session.scalar(select(func.count()).select_from(User).where(
            (func.lower(User.username) == username.lower()) | (func.lower(User.email) == email.lower())
        ))
        if matches:
            raise click.ClickException("The requested username or email conflicts with an existing account.")
        click.echo("No case-insensitive username or email conflict found in the selected database.")


    @app.cli.command("promote-admin")
    @click.argument("username")
    @click.option("--expect-id", type=int, required=True)
    def promote_admin(username, expect_id):
        """Grant admin access to one exact, independently verified account."""
        change_role(username, expect_id, "admin", "admin_promote")

    @app.cli.command("revoke-admin")
    @click.argument("username")
    @click.option("--expect-id", type=int, required=True)
    def revoke_admin(username, expect_id):
        """Remove admin access from one exact, independently verified account."""
        change_role(username, expect_id, "user", "admin_revoke")

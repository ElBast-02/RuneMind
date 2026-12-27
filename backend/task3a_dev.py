"""Start the existing fictional Task 3A database and a dedicated local Mailpit."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.request import urlopen

from sqlalchemy import create_engine, select
from werkzeug.serving import make_server

from .app import create_app
from .config import PROJECT_ROOT, get_database_url
from .models.equipment import CatalogItem, CatalogSource
from .task3a_import import check_address, read_pilot, verify_target

HOST = "127.0.0.1"
PREFERRED_PORTS = (5000, 8025, 1025)
PILOT = PROJECT_ROOT / "tests/fixtures/task3a-pilot.json"


def task_for_target(target):
    for task in ("3b", "4", "5", "5j"):
        if (target or "").startswith(f"runemind_test_task{task}_"):
            return task
    return "3a"


def line_ending_digests(path):
    """SHA-256 of a made-up file with Linux and with Windows line endings.

    Git used to save these files with either one, so an older database can hold either checksum.
    """
    linux = path.read_bytes().replace(b"\r\n", b"\n")
    return {hashlib.sha256(raw).hexdigest() for raw in (linux, linux.replace(b"\n", b"\r\n"))}


def verify_catalog(url, target):
    """Check the existing pilot using a read-only connection; never migrate it. Return the number of records."""
    task = task_for_target(target)
    check_address(url, target, task=task)
    pilot = PILOT if task == "3a" else PROJECT_ROOT / f"tests/fixtures/task{task}-pilot.json"
    source, rows, _ = read_pilot(pilot, hashlib.sha256(pilot.read_bytes()).hexdigest(), task=task)
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            verify_target(connection, target, task=task)
            sources = connection.execute(select(CatalogSource.__table__)).mappings().all()
            items = connection.execute(select(CatalogItem.__table__)).mappings().all()
            if len(sources) != 1 or (
                sources[0]["revision"], sources[0]["availability"], sources[0]["provenance"]
            ) != (source["revision"], "fixture", source) or sources[0]["digest"] not in line_ending_digests(pilot):
                raise ValueError("The existing database must contain only the pinned fictional pilot source.")
            expected = {(row["category"], row["game_id"]): row for row in rows}
            actual = {(row["category"], row["game_id"]): {key: row[key] for key in rows[0]} for row in items}
            if len(items) != len(rows) or actual != expected:
                raise ValueError("The existing catalog differs from the pinned fictional pilot.")
            return len(items)
    finally:
        engine.dispose()


def choose_ports(preferred=PREFERRED_PORTS):
    """Reserve distinct loopback ports together while checking for conflicts."""
    with ExitStack() as stack:
        selected = []
        for port in preferred:
            sock = stack.enter_context(socket.socket())
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind((HOST, port))
            except OSError:
                sock.bind((HOST, 0))
            selected.append(sock.getsockname()[1])
        return tuple(selected)


def find_mailpit(explicit):
    candidate = explicit or os.environ.get("RUNEMIND_MAILPIT_EXE") or shutil.which("mailpit")
    if not candidate:
        raise ValueError("Specify --mailpit with the Mailpit executable path, or set RUNEMIND_MAILPIT_EXE.")
    path = Path(candidate).expanduser().resolve()
    if not path.is_file():
        raise ValueError("The selected Mailpit executable does not exist.")
    return path


@contextmanager
def mailpit_service(binary, web, smtp):
    """Own only the child process started by this invocation."""
    process = subprocess.Popen(
        [str(binary), "--listen", f"{HOST}:{web}", "--smtp", f"{HOST}:{smtp}"],
        cwd=PROJECT_ROOT, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    try:
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("The dedicated Mailpit process exited during startup.")
            try:
                with urlopen(f"http://{HOST}:{web}/api/v1/messages", timeout=1) as response:
                    inbox = json.load(response)
                with socket.create_connection((HOST, smtp), timeout=1) as connection:
                    if connection.recv(256).startswith(b"220") and isinstance(inbox.get("total"), int):
                        break
            except (OSError, ValueError):
                time.sleep(.15)
        else:
            raise RuntimeError("The dedicated Mailpit HTTP and SMTP listeners did not become ready.")
        yield
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def local_mail(app_port, smtp_port):
    """Send every message to the inbox on this computer, and point its links at this website."""
    return {
        "MAIL_MODE": "smtp",
        "SMTP_HOST": HOST,
        "SMTP_PORT": smtp_port,
        "SMTP_SECURITY": "local",
        "SMTP_FROM": "runemind@example.invalid",
        "SMTP_USERNAME": None,
        "SMTP_PASSWORD": None,
        "PUBLIC_BASE_URL": f"http://{HOST}:{app_port}",
        "SESSION_COOKIE_SECURE": False,
    }


def local_settings(url, app_port, smtp_port):
    """Settings for a test website that runs only on this computer."""
    return local_mail(app_port, smtp_port) | {
        "SQLALCHEMY_DATABASE_URI": url,
        "CREATE_TEST_SCHEMA": False,
        "EQUIPMENT_ENABLED": True,
        "EQUIPMENT_PREVIEW_ENABLED": False,
    }


def development_app(url, app_port, smtp_port):
    task = task_for_target(url.database)
    check_address(url, url.database, task=task)
    return create_app(local_settings(url, app_port, smtp_port) | {
        "SECRET_KEY": secrets.token_hex(32),
        "SESSION_COOKIE_NAME": f"runemind_task{task}_session",
        "CATALOG_TEST_FIXTURES": True,
    })


def serve(make_app, url, binary, label):
    """Run the website and its own local inbox until Ctrl+C."""
    app_port, mail_web, smtp = choose_ports()
    for original, selected in zip(PREFERRED_PORTS, (app_port, mail_web, smtp)):
        if original != selected:
            print(f"Port {original} unavailable; using {selected}. Existing services were left running.", flush=True)
    app = make_app(url, app_port, smtp)
    with make_server(HOST, app_port, app, threaded=True) as server, mailpit_service(binary, mail_web, smtp):
        print(f"Database: {url.database} ({label})", flush=True)
        print(f"RuneMind: http://{HOST}:{app_port}", flush=True)
        print(f"Mailpit: http://{HOST}:{mail_web} | SMTP: {HOST}:{smtp}", flush=True)
        print("Press Ctrl+C to stop this RuneMind instance and its dedicated Mailpit.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Existing guarded fictional task database")
    parser.add_argument("--mailpit", help="Path to the Mailpit executable")
    args = parser.parse_args()
    url = get_database_url().set(database=args.database)
    try:
        verify_catalog(url, args.database)
        binary = find_mailpit(args.mailpit)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    serve(development_app, url, binary, "fictional pilot")


if __name__ == "__main__":
    main()

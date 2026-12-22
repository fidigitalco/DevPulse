"""Command line jobs: ``python -m app.cli sync|fx|digest|run|diagnose|doctor|copy-db|reset-password``.

Use these from cron when the in-process scheduler is disabled (SCHEDULER_ENABLED=false).
"""

import argparse
import json

from sqlalchemy import select

from app.db import SessionLocal
from app.main import init_db
from app.models import Integration, Workspace


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    parser.add_argument(
        "command",
        choices=["sync", "fx", "digest", "run", "diagnose", "doctor", "plan", "copy-db", "reset-password"],
    )
    parser.add_argument(
        "provider",
        nargs="?",
        help="diagnose: e.g. admob, google_play_console; plan: free or pro; "
        "reset-password: the account's e-mail",
    )
    parser.add_argument("--days", type=int, default=14, help="for diagnose: days to fetch")
    parser.add_argument(
        "--all", action="store_true", help="sync every connected integration, not only due ones"
    )
    parser.add_argument("--workspace", type=int, help="for diagnose, doctor and plan: the workspace id")
    parser.add_argument("--until", help="for plan pro: last day of the paid period (YYYY-MM-DD)")
    parser.add_argument(
        "--from", dest="source", help="for copy-db: source DATABASE_URL (copied into DATABASE_URL)"
    )
    args = parser.parse_args()
    if args.command == "copy-db":
        from app.copydb import copy_database
        from app.db import engine

        if not args.source:
            parser.error("copy-db needs --from <source database url>")
        for table, count in copy_database(args.source, engine).items():
            print(f"{table}: {count}")
        return
    init_db()
    with SessionLocal() as db:
        if args.command == "reset-password":
            # For servers without SMTP. The password is typed, so it stays out of the shell history.
            import getpass

            from sqlalchemy import func

            from app.auth.passwords import hash_password
            from app.auth.sessions import revoke_user_sessions
            from app.models import User
            from app.schemas import PASSWORD_MIN

            user = db.scalar(select(User).where(func.lower(User.email) == (args.provider or "").lower()))
            if user is None:
                parser.error("reset-password needs the e-mail of an existing account")
            password = getpass.getpass("New password: ")
            if len(password) < PASSWORD_MIN:
                parser.error(f"the password needs at least {PASSWORD_MIN} characters")
            user.password_hash = hash_password(password)
            revoke_user_sessions(db, user)
            db.commit()
            print("Password changed; every device is signed out.")
        elif args.command == "plan":
            from datetime import datetime

            if args.provider not in (None, "free", "pro"):
                parser.error("plan takes free or pro")
            for ws in db.scalars(select(Workspace).order_by(Workspace.id)):
                if args.workspace is not None and ws.id == args.workspace and args.provider:
                    ws.plan = args.provider
                    ws.plan_until = datetime.fromisoformat(args.until) if args.until else None
                    db.commit()
                until = f" until {ws.plan_until:%Y-%m-%d}" if ws.plan_until else ""
                print(f"{ws.id}\t{ws.name}\t{ws.plan}{until}")
            if args.provider and args.workspace is None:
                parser.error("plan free|pro needs --workspace <id> (run `plan` alone to list them)")
        elif args.command == "doctor":
            from app.doctor import doctor

            print("\n".join(doctor(db, args.workspace)))
        elif args.command == "diagnose":
            from app.diagnose import diagnose

            rows = db.scalars(select(Integration).where(Integration.credential.has())).all()
            rows = [i for i in rows if not args.provider or i.provider == args.provider]
            rows = [i for i in rows if args.workspace is None or i.workspace_id == args.workspace]
            if not rows:
                print("No connected integration with stored credentials.")
            for i in rows:
                ws = db.get(Workspace, i.workspace_id)
                print(f"== workspace {i.workspace_id} ({ws.name if ws else '?'})")
                print(diagnose(i, args.days), end="\n\n")
        elif args.command == "run":
            from app.scheduler import run_jobs_once

            print(json.dumps(run_jobs_once(), default=str))
        elif args.command == "fx":
            from app.currency import refresh_rates

            print(f"stored rates for {refresh_rates(db)} days")
        elif args.command == "digest":
            from app.services.notify import send_weekly_digest

            for ws in db.scalars(select(Workspace)):
                print(ws.name, "sent" if send_weekly_digest(db, ws, force=True) else "not sent")
        else:
            from app.services.sync import run_live_sync, sync_all_due

            if args.all:
                rows = db.scalars(
                    select(Integration).where(Integration.status.in_(("connected", "error")))
                ).all()
                runs = [run_live_sync(db, i) for i in rows if i.credential is not None]
            else:
                runs = sync_all_due(db)
            for r in runs:
                print(r.integration.provider, r.status, r.records_inserted, r.error or "")


if __name__ == "__main__":
    main()

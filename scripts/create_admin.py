"""Create (or reset) an administrator account - use in production where demo accounts are disabled.

    python scripts/create_admin.py --email you@example.org --name "Your Name"
The password is read interactively (never passed on the command line).
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from sqlalchemy import select  # noqa: E402

from app.authentication.security import hash_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.seed import init_db  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--email", required=True); ap.add_argument("--name", required=True)
a = ap.parse_args()
pw = getpass.getpass("New admin password (12+ chars): ")
if len(pw) < 12 or pw != getpass.getpass("Repeat: "):
    sys.exit("Passwords must match and be at least 12 characters.")
init_db(demo=False)
with SessionLocal() as db:
    role = db.scalar(select(Role).where(Role.name == "admin"))
    u = db.scalar(select(User).where(User.email == a.email.lower()))
    if u:
        u.password_hash, u.role_id, u.is_active = hash_password(pw), role.id, True
    else:
        db.add(User(email=a.email.lower(), full_name=a.name, password_hash=hash_password(pw), role_id=role.id))
    db.commit()
print("Admin account ready:", a.email)

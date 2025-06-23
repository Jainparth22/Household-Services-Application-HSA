"""Demo accounts for a local walkthrough:  DEMO_PASSWORD=... python seed_demo.py"""
import os
import sys

from dotenv import load_dotenv

load_dotenv()

from backend.app import create_app  # noqa: E402
from backend.models import db  # noqa: E402
from backend.models.customer import Customer  # noqa: E402
from backend.models.professional import Professional  # noqa: E402
from backend.models.user import User  # noqa: E402

password = os.getenv("DEMO_PASSWORD", "")
if len(password) < 8:
    sys.exit("Set DEMO_PASSWORD (8+ characters) first.")


def user(email, name, role):
    if User.query.filter_by(email=email).first():
        return None
    account = User(email=email, username=name, role=role)
    account.set_password(password)
    db.session.add(account)
    db.session.flush()
    return account


with create_app().app_context():
    account = user("customer@demo.test", "Demo Customer", "customer")
    if account:
        db.session.add(Customer(user_id=account.id, full_name="Demo Customer",
                                address="12 Sample Street", pincode="462001"))
    for email, name, category in [("cleaner@demo.test", "Demo Cleaner", "Cleaning"),
                                  ("plumber@demo.test", "Demo Plumber", "Plumbing")]:
        account = user(email, name, "professional")
        if account:
            db.session.add(Professional(user_id=account.id, full_name=name,
                                        service_type=category, status="approved",
                                        experience="3 years", pincode="462001"))
    db.session.commit()
    print("Demo accounts ready: customer@demo.test, cleaner@demo.test, plumber@demo.test")

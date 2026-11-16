"""
seed_demo_data.py
Creates (or removes) a demo account filled with realistic sample data, so the
screenshots for the report look complete without typing everything by hand.

Run from the project root, with the virtual environment active:

    py tools/seed_demo_data.py            create / refresh the demo account
    py tools/seed_demo_data.py --remove   delete the demo account and its data

Login:  username  demo      password  demo1234
Only the "demo" account is touched; every other account is left alone.
"""
import os
import random
import sys
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app import app, db, User, Expense, Budget  # noqa: E402

USERNAME, EMAIL, PASSWORD = "demo", "demo@example.com", "demo1234"

# This month's expenses: (category, description, amount in KES)
THIS_MONTH = [
    ("Rent", "Hostel rent", 6000),
    ("Matatu/Boda Boda", "Matatu to Nakuru town", 400),
    ("Matatu/Boda Boda", "Boda boda to campus", 300),
    ("Matatu/Boda Boda", "Matatu home for the weekend", 450),
    ("Matatu/Boda Boda", "Boda boda in the rain", 350),
    ("Matatu/Boda Boda", "Matatu to Kabarak", 500),
    ("Matatu/Boda Boda", "Matatu to town for printing", 400),
    ("Matatu/Boda Boda", "Boda boda to the stage", 250),
    ("Food", "Lunch at the cafeteria", 350),
    ("Food", "Groceries (Nakuru market)", 600),
    ("Food", "Supper", 280),
    ("Food", "Weekend groceries", 700),
    ("Food", "Breakfast and tea", 320),
    ("Food", "Lunch with friends", 500),
    ("Food", "Groceries", 550),
    ("Food", "Snacks", 450),
    ("Food", "Lunch", 400),
    ("Food", "Dinner", 450),
    ("Food", "Cooking gas refill", 500),
    ("Airtime/Data", "Airtime", 100),
    ("Airtime/Data", "Airtime top-up", 250),
    ("Airtime/Data", "Weekly data bundle", 500),
    ("M-Pesa Fees", "M-Pesa withdrawal fee", 30),
    ("M-Pesa Fees", "M-Pesa withdrawal fee", 55),
    ("M-Pesa Fees", "Send money fee", 25),
    ("M-Pesa Fees", "M-Pesa withdrawal fee", 45),
    ("Chama/Harambee", "Chama monthly contribution", 500),
    ("Chama/Harambee", "Harambee contribution", 300),
    ("Utilities", "KPLC tokens", 500),
    ("Other", "Printing assignments", 150),
]

# Budgets for this month: category -> amount in KES
BUDGETS = {
    "Matatu/Boda Boda": 3000,
    "Food": 6000,
    "Airtime/Data": 1500,
    "Rent": 8000,
    "M-Pesa Fees": 500,
    "Chama/Harambee": 1000,
    "Utilities": 1000,
}

OLDER_CATEGORIES = ["Food", "Matatu/Boda Boda", "Airtime/Data", "Rent", "Utilities", "Chama/Harambee", "Other"]


def remove_demo():
    user = User.query.filter_by(username=USERNAME).first()
    if user:
        db.session.delete(user)   # expenses and budgets are deleted with it
        db.session.commit()
    return user is not None


def create_demo():
    today = date.today()
    user = User(username=USERNAME, email=EMAIL)
    user.set_password(PASSWORD)
    db.session.add(user)
    db.session.flush()

    # Spread this month's expenses from the 1st up to today
    n = len(THIS_MONTH)
    for i, (category, description, amount) in enumerate(THIS_MONTH):
        day = 1 + (i * (today.day - 1)) // max(n - 1, 1)
        db.session.add(Expense(user_id=user.id, date=date(today.year, today.month, day),
                               amount=amount, category=category, description=description))

    for category, amount in BUDGETS.items():
        db.session.add(Budget(user_id=user.id, category=category, month=today.month,
                              year=today.year, amount=amount))

    # A few expenses in each of the previous 4 months, for the six-month summary
    rng = random.Random(42)
    for back in range(1, 5):
        m, y = today.month - back, today.year
        while m <= 0:
            m += 12
            y -= 1
        for _ in range(9):
            db.session.add(Expense(user_id=user.id, date=date(y, m, rng.randint(1, 28)),
                                   amount=rng.randrange(150, 2500, 50),
                                   category=rng.choice(OLDER_CATEGORIES), description="Earlier expense"))
    db.session.commit()


if __name__ == "__main__":
    with app.app_context():
        if "--remove" in sys.argv:
            print("Demo account removed." if remove_demo() else "No demo account found.")
        else:
            remove_demo()
            create_demo()
            print("Demo account ready.\n  username: demo\n  password: demo1234")
            print("To finish the budget-alert screenshot, add one more Matatu/Boda Boda expense of KES 500.")

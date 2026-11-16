"""
app.py
KenyaBudget Tracker - a personal expense & budget tracking app for
Kenyan students and youth.

Run with:  python app.py
"""

import csv
import hashlib
import io
import smtplib
from email.message import EmailMessage
from datetime import datetime, date
from calendar import month_name

import pytz
from flask import (
    Flask, render_template, redirect, url_for, flash, request,
    Response, session
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, login_required,
    logout_user, current_user
)
from flask_wtf import FlaskForm
from wtforms import (
    StringField, PasswordField, DecimalField, SelectField,
    DateField, TextAreaField, SubmitField, BooleanField
)
from wtforms.validators import (
    DataRequired, Email, Length, EqualTo, NumberRange, Optional
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy import func, extract

from config import Config, DEV_SECRET_KEY

# ---------------------------------------------------------------------------
# App & extensions setup
# ---------------------------------------------------------------------------

app = Flask(__name__)
app.config.from_object(Config)

if app.config["IS_PRODUCTION"]:
    # Never run the live site with the public development key.
    if app.config["SECRET_KEY"] == DEV_SECRET_KEY:
        raise RuntimeError("Set a strong SECRET_KEY environment variable before running in production.")
    # Render (like most hosts) sits behind a proxy that terminates HTTPS. Trust its
    # forwarded headers so the app knows the real scheme and host; this is what makes
    # password-reset links start with https:// and the correct address.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please log in to access that page."
login_manager.login_message_category = "warning"

EAT = pytz.timezone(app.config["TIMEZONE"])

# Kenyan-specific expense categories used throughout the app.
CATEGORIES = [
    "Matatu/Boda Boda",
    "Airtime/Data",
    "Food",
    "Rent",
    "M-Pesa Fees",
    "Chama/Harambee",
    "Transport",
    "Utilities",
    "Other",
]


def now_eat():
    """Return the current datetime in East Africa Time."""
    return datetime.now(EAT)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=now_eat)

    expenses = db.relationship(
        "Expense", backref="user", lazy=True, cascade="all, delete-orphan"
    )
    budgets = db.relationship(
        "Budget", backref="user", lazy=True, cascade="all, delete-orphan"
    )

    def set_password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password_hash, raw_password)


class Expense(db.Model):
    __tablename__ = "expenses"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    date = db.Column(db.Date, nullable=False, default=lambda: now_eat().date())
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=now_eat)


class Budget(db.Model):
    __tablename__ = "budgets"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    month = db.Column(db.Integer, nullable=False)   # 1-12
    year = db.Column(db.Integer, nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)

    __table_args__ = (
        db.UniqueConstraint("user_id", "category", "month", "year",
                             name="uq_budget_user_category_month_year"),
    )


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ---------------------------------------------------------------------------
# Forms
# ---------------------------------------------------------------------------

class RegisterForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")]
    )
    agree = BooleanField(
        "I have read and agree to the Privacy Notice",
        validators=[DataRequired(message="You must agree to the Privacy Notice to create an account.")]
    )
    submit = SubmitField("Create Account")


class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Log In")


class ForgotPasswordForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    submit = SubmitField("Send Reset Link")


class ResetPasswordForm(FlaskForm):
    password = PasswordField("New Password", validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")]
    )
    submit = SubmitField("Reset Password")


class DeleteAccountForm(FlaskForm):
    password = PasswordField("Your password", validators=[DataRequired()])
    confirm = StringField("Type DELETE to confirm", validators=[DataRequired()])
    submit = SubmitField("Delete my account permanently")


class ExpenseForm(FlaskForm):
    date = DateField("Date", validators=[DataRequired()], default=lambda: now_eat().date())
    amount = DecimalField("Amount (KES)", validators=[DataRequired(), NumberRange(min=0.01)], places=2)
    category = SelectField("Category", choices=[(c, c) for c in CATEGORIES], validators=[DataRequired()])
    description = TextAreaField("Description (optional)", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Save Expense")


class BudgetForm(FlaskForm):
    category = SelectField("Category", choices=[(c, c) for c in CATEGORIES], validators=[DataRequired()])
    amount = DecimalField("Monthly Budget (KES)", validators=[DataRequired(), NumberRange(min=0.01)], places=2)
    submit = SubmitField("Save Budget")


# ---------------------------------------------------------------------------
# Custom Jinja filters
# ---------------------------------------------------------------------------

@app.template_filter("kes")
def kes_filter(value):
    """Format a number as Kenyan Shillings, e.g. 'KES 2,450.00'."""
    try:
        amount = float(value)
    except (TypeError, ValueError):
        amount = 0.0
    return f"KES {amount:,.2f}"


@app.context_processor
def inject_globals():
    """Make helper values available to every template."""
    return {
        "current_year": now_eat().year,
        "app_name": "KenyaBudget Tracker",
        "contact_email": app.config["CONTACT_EMAIL"],
        "developer_name": app.config["DEVELOPER_NAME"],
    }


@app.after_request
def set_security_headers(response):
    """Basic browser-side protections added to every response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if app.config["IS_PRODUCTION"]:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def get_month_bounds(year, month):
    """Return (first_day, last_day) date objects for the given month/year."""
    first_day = date(year, month, 1)
    if month == 12:
        last_day = date(year, 12, 31)
    else:
        next_month_first = date(year, month + 1, 1)
        last_day = date(next_month_first.year, next_month_first.month, 1)
        last_day = last_day.replace(day=1)
        from datetime import timedelta
        last_day = last_day - timedelta(days=1)
    return first_day, last_day


def get_category_spend(user_id, year, month, category=None):
    """Return total spent for a user in a given month, optionally filtered by category."""
    query = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).filter(
        Expense.user_id == user_id,
        extract("year", Expense.date) == year,
        extract("month", Expense.date) == month,
    )
    if category:
        query = query.filter(Expense.category == category)
    return float(query.scalar() or 0)


def build_budget_progress(user_id, year, month):
    """Return a list of dicts describing budget vs actual spend per category."""
    budgets = Budget.query.filter_by(user_id=user_id, year=year, month=month).all()
    progress = []
    for b in budgets:
        spent = get_category_spend(user_id, year, month, b.category)
        budget_amount = float(b.amount)
        pct = (spent / budget_amount * 100) if budget_amount > 0 else 0
        if pct >= 100:
            color = "danger"
        elif pct >= 80:
            color = "warning"
        else:
            color = "success"
        progress.append({
            "id": b.id,
            "category": b.category,
            "budget": budget_amount,
            "spent": spent,
            "remaining": budget_amount - spent,
            "pct": min(pct, 100),
            "raw_pct": pct,
            "color": color,
        })
    return progress


def check_budget_alert(user_id, expense_category, year, month):
    """Flash a warning/danger message if the category budget is near/over limit."""
    budget = Budget.query.filter_by(
        user_id=user_id, category=expense_category, year=year, month=month
    ).first()
    if not budget:
        return

    spent = get_category_spend(user_id, year, month, expense_category)
    budget_amount = float(budget.amount)
    if budget_amount <= 0:
        return

    ratio = spent / budget_amount
    warn_threshold = app.config["BUDGET_WARNING_THRESHOLD"]
    exceed_threshold = app.config["BUDGET_EXCEEDED_THRESHOLD"]

    if ratio >= exceed_threshold:
        flash(
            f"⚠️ You have EXCEEDED your {expense_category} budget for "
            f"{month_name[month]}! Spent {kes_filter(spent)} of {kes_filter(budget_amount)}.",
            "danger"
        )
    elif ratio >= warn_threshold:
        flash(
            f"⚠️ You're nearing your {expense_category} budget for "
            f"{month_name[month]}: {kes_filter(spent)} of {kes_filter(budget_amount)} used.",
            "warning"
        )


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = RegisterForm()
    if form.validate_on_submit():
        existing_user = User.query.filter(
            (User.username == form.username.data) | (User.email == form.email.data)
        ).first()
        if existing_user:
            flash("A user with that username or email already exists.", "danger")
            return render_template("register.html", form=form)

        user = User(username=form.username.data.strip(), email=form.email.data.strip().lower())
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        flash("Account created successfully! You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data.strip()).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            flash(f"Welcome back, {user.username}!", "success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("dashboard"))
        flash("Invalid username or password.", "danger")

    return render_template("login.html", form=form)


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Password recovery
# ---------------------------------------------------------------------------
# Flow: user enters their email -> we email a signed, time-limited link ->
# the link opens a form where they choose a new password.
# The token is signed with the app's SECRET_KEY (nothing is stored in the
# database), expires after PASSWORD_RESET_MAX_AGE seconds, and stops working as
# soon as the password changes, so each link can only be used once.

def _reset_serializer():
    return URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="password-reset")


def _password_fingerprint(user):
    """Short fingerprint of the current password hash, embedded in the token."""
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def generate_reset_token(user):
    return _reset_serializer().dumps({"uid": user.id, "fp": _password_fingerprint(user)})


def verify_reset_token(token):
    """Return the User for a valid, unexpired, unused token; otherwise None."""
    try:
        data = _reset_serializer().loads(token, max_age=app.config["PASSWORD_RESET_MAX_AGE"])
    except (BadSignature, SignatureExpired):
        return None
    user = db.session.get(User, data.get("uid"))
    if user is None or data.get("fp") != _password_fingerprint(user):
        return None
    return user


def send_reset_email(user, link):
    """Email the reset link to the user.

    If no mail server is configured (the normal case while developing), the
    link is printed in the terminal instead, so the feature can be tested
    without any email account.
    """
    minutes = app.config["PASSWORD_RESET_MAX_AGE"] // 60
    server = app.config.get("MAIL_SERVER")
    if not server:
        print(f"\n[DEV] Password reset link for {user.email} (valid {minutes} minutes):\n{link}\n", flush=True)
        return

    msg = EmailMessage()
    msg["Subject"] = "Reset your KenyaBudget Tracker password"
    msg["From"] = app.config["MAIL_SENDER"]
    msg["To"] = user.email
    msg.set_content(
        f"Hello {user.username},\n\n"
        f"Use the link below to choose a new password. It is valid for {minutes} minutes "
        f"and can be used once.\n\n{link}\n\n"
        "If you did not ask for this, you can ignore this email; your password has not changed.\n"
    )
    try:
        with smtplib.SMTP(server, app.config["MAIL_PORT"], timeout=10) as smtp:
            if app.config["MAIL_USE_TLS"]:
                smtp.starttls()
            if app.config.get("MAIL_USERNAME"):
                smtp.login(app.config["MAIL_USERNAME"], app.config["MAIL_PASSWORD"])
            smtp.send_message(msg)
    except Exception:
        # Never reveal mail problems to the visitor; record them for the developer.
        app.logger.exception("Could not send password reset email")


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        if user:
            link = url_for("reset_password", token=generate_reset_token(user), _external=True)
            send_reset_email(user, link)
        # Same message whether or not the email exists, so this form cannot be
        # used to find out which emails are registered.
        minutes = app.config["PASSWORD_RESET_MAX_AGE"] // 60
        flash(
            "If an account with that email exists, a password reset link has been sent. "
            f"The link is valid for {minutes} minutes.",
            "info",
        )
        return redirect(url_for("login"))

    return render_template("forgot_password.html", form=form)


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    user = verify_reset_token(token)
    if user is None:
        flash("That reset link is invalid or has expired. Please request a new one.", "danger")
        return redirect(url_for("forgot_password"))

    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        db.session.commit()
        flash("Your password has been reset. You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("reset_password.html", form=form)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    today = now_eat().date()
    year, month = today.year, today.month

    total_spent = get_category_spend(current_user.id, year, month)
    total_budget = float(
        db.session.query(func.coalesce(func.sum(Budget.amount), 0)).filter_by(
            user_id=current_user.id, year=year, month=month
        ).scalar() or 0
    )
    remaining = total_budget - total_spent

    txn_count = Expense.query.filter(
        Expense.user_id == current_user.id,
        extract("year", Expense.date) == year,
        extract("month", Expense.date) == month,
    ).count()

    recent_expenses = (
        Expense.query.filter_by(user_id=current_user.id)
        .order_by(Expense.date.desc(), Expense.created_at.desc())
        .limit(5)
        .all()
    )

    budget_progress = build_budget_progress(current_user.id, year, month)

    return render_template(
        "dashboard.html",
        total_spent=total_spent,
        total_budget=total_budget,
        remaining=remaining,
        txn_count=txn_count,
        recent_expenses=recent_expenses,
        budget_progress=budget_progress,
        month_label=f"{month_name[month]} {year}",
    )


# ---------------------------------------------------------------------------
# Expense routes
# ---------------------------------------------------------------------------

@app.route("/expenses")
@login_required
def expenses():
    query = Expense.query.filter_by(user_id=current_user.id)

    category_filter = request.args.get("category", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    if category_filter:
        query = query.filter(Expense.category == category_filter)
    if start_date:
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d").date()
            query = query.filter(Expense.date >= start)
        except ValueError:
            flash("Invalid start date format.", "warning")
    if end_date:
        try:
            end = datetime.strptime(end_date, "%Y-%m-%d").date()
            query = query.filter(Expense.date <= end)
        except ValueError:
            flash("Invalid end date format.", "warning")

    expense_list = query.order_by(Expense.date.desc(), Expense.created_at.desc()).all()
    total = sum(float(e.amount) for e in expense_list)

    return render_template(
        "expenses.html",
        expenses=expense_list,
        categories=CATEGORIES,
        total=total,
        category_filter=category_filter,
        start_date=start_date,
        end_date=end_date,
    )


@app.route("/expenses/add", methods=["GET", "POST"])
@login_required
def add_expense():
    form = ExpenseForm()
    if form.validate_on_submit():
        expense = Expense(
            user_id=current_user.id,
            date=form.date.data,
            amount=form.amount.data,
            category=form.category.data,
            description=form.description.data.strip() if form.description.data else None,
        )
        db.session.add(expense)
        db.session.commit()

        flash(f"Expense of {kes_filter(form.amount.data)} added successfully.", "success")

        # Real-time budget alert check
        check_budget_alert(current_user.id, form.category.data, form.date.data.year, form.date.data.month)

        return redirect(url_for("expenses"))

    return render_template("add_expense.html", form=form)


@app.route("/expenses/edit/<int:expense_id>", methods=["GET", "POST"])
@login_required
def edit_expense(expense_id):
    expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first()
    if not expense:
        flash("Expense not found.", "danger")
        return redirect(url_for("expenses"))

    form = ExpenseForm(obj=expense)
    if form.validate_on_submit():
        expense.date = form.date.data
        expense.amount = form.amount.data
        expense.category = form.category.data
        expense.description = form.description.data.strip() if form.description.data else None
        db.session.commit()

        flash("Expense updated successfully.", "success")
        check_budget_alert(current_user.id, form.category.data, form.date.data.year, form.date.data.month)

        return redirect(url_for("expenses"))

    return render_template("edit_expense.html", form=form, expense=expense)


@app.route("/expenses/delete/<int:expense_id>", methods=["POST"])
@login_required
def delete_expense(expense_id):
    expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first()
    if not expense:
        flash("Expense not found.", "danger")
    else:
        db.session.delete(expense)
        db.session.commit()
        flash("Expense deleted.", "info")
    return redirect(url_for("expenses"))


# ---------------------------------------------------------------------------
# Budget routes
# ---------------------------------------------------------------------------

@app.route("/budgets", methods=["GET", "POST"])
@login_required
def budgets():
    today = now_eat().date()
    year, month = today.year, today.month

    form = BudgetForm()
    if form.validate_on_submit():
        existing = Budget.query.filter_by(
            user_id=current_user.id, category=form.category.data, year=year, month=month
        ).first()
        if existing:
            existing.amount = form.amount.data
            flash(f"Budget for {form.category.data} updated.", "success")
        else:
            new_budget = Budget(
                user_id=current_user.id,
                category=form.category.data,
                month=month,
                year=year,
                amount=form.amount.data,
            )
            db.session.add(new_budget)
            flash(f"Budget for {form.category.data} set.", "success")
        db.session.commit()
        return redirect(url_for("budgets"))

    progress = build_budget_progress(current_user.id, year, month)
    budgeted_categories = {p["category"] for p in progress}
    available_categories = [c for c in CATEGORIES if c not in budgeted_categories]

    return render_template(
        "budgets.html",
        form=form,
        progress=progress,
        month_label=f"{month_name[month]} {year}",
        available_categories=available_categories,
    )


@app.route("/budgets/delete/<int:budget_id>", methods=["POST"])
@login_required
def delete_budget(budget_id):
    budget = Budget.query.filter_by(id=budget_id, user_id=current_user.id).first()
    if not budget:
        flash("Budget not found.", "danger")
    else:
        db.session.delete(budget)
        db.session.commit()
        flash("Budget removed.", "info")
    return redirect(url_for("budgets"))


# ---------------------------------------------------------------------------
# Reports routes
# ---------------------------------------------------------------------------

@app.route("/reports")
@login_required
def reports():
    today = now_eat().date()
    year = int(request.args.get("year", today.year))
    month = int(request.args.get("month", today.month))

    # Spending by category (for pie chart)
    category_totals = (
        db.session.query(Expense.category, func.sum(Expense.amount))
        .filter(
            Expense.user_id == current_user.id,
            extract("year", Expense.date) == year,
            extract("month", Expense.date) == month,
        )
        .group_by(Expense.category)
        .all()
    )
    chart_labels = [row[0] for row in category_totals]
    chart_values = [float(row[1]) for row in category_totals]

    # Monthly summary table (last 6 months)
    monthly_summary = []
    m, y = month, year
    for _ in range(6):
        total = get_category_spend(current_user.id, y, m)
        monthly_summary.append({"label": f"{month_name[m]} {y}", "total": total, "month": m, "year": y})
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    monthly_summary.reverse()

    total_month = sum(chart_values)

    return render_template(
        "reports.html",
        chart_labels=chart_labels,
        chart_values=chart_values,
        monthly_summary=monthly_summary,
        total_month=total_month,
        selected_year=year,
        selected_month=month,
        month_label=f"{month_name[month]} {year}",
    )


@app.route("/reports/export_csv")
@login_required
def export_csv():
    today = now_eat().date()
    year = int(request.args.get("year", today.year))
    month = int(request.args.get("month", today.month))

    expense_list = (
        Expense.query.filter(
            Expense.user_id == current_user.id,
            extract("year", Expense.date) == year,
            extract("month", Expense.date) == month,
        )
        .order_by(Expense.date.asc())
        .all()
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Category", "Amount (KES)", "Description"])
    for e in expense_list:
        writer.writerow([e.date.isoformat(), e.category, f"{float(e.amount):.2f}", e.description or ""])

    filename = f"kenyabudget_expenses_{year}_{month:02d}.csv"
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------------------------
# Privacy and account routes
# ---------------------------------------------------------------------------

@app.route("/privacy")
def privacy():
    """Public Privacy Notice (linked from the footer and the registration form)."""
    return render_template("privacy.html")


@app.route("/account")
@login_required
def account():
    return render_template("account.html", form=DeleteAccountForm())


@app.route("/account/export")
@login_required
def export_my_data():
    """Download everything the user has entered (right of access / portability)."""
    expenses_list = (
        Expense.query.filter_by(user_id=current_user.id)
        .order_by(Expense.date.asc(), Expense.id.asc()).all()
    )
    budget_list = (
        Budget.query.filter_by(user_id=current_user.id)
        .order_by(Budget.year.asc(), Budget.month.asc(), Budget.category.asc()).all()
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Account", current_user.username, current_user.email])
    writer.writerow([])
    writer.writerow(["EXPENSES"])
    writer.writerow(["Date", "Category", "Amount (KES)", "Description"])
    for e in expenses_list:
        writer.writerow([e.date.isoformat(), e.category, f"{float(e.amount):.2f}", e.description or ""])
    writer.writerow([])
    writer.writerow(["BUDGETS"])
    writer.writerow(["Year", "Month", "Category", "Amount (KES)"])
    for b in budget_list:
        writer.writerow([b.year, b.month, b.category, f"{float(b.amount):.2f}"])
    return Response(
        output.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=my_kenyabudget_data.csv"},
    )


@app.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    """Permanently delete the logged-in user's account and all of their data."""
    form = DeleteAccountForm()
    if not form.validate_on_submit():
        flash("Please enter your password and type DELETE to confirm.", "warning")
        return redirect(url_for("account"))
    user = db.session.get(User, current_user.id)
    if not user.check_password(form.password.data):
        flash("That password is not correct, so nothing was deleted.", "danger")
        return redirect(url_for("account"))
    if form.confirm.data.strip() != "DELETE":
        flash("You must type DELETE (in capital letters) to confirm.", "warning")
        return redirect(url_for("account"))

    logout_user()
    db.session.delete(user)   # expenses and budgets are deleted with the user
    db.session.commit()
    flash("Your account and all of its data have been permanently deleted.", "info")
    return redirect(url_for("register"))


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def not_found_error(error):
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template("error.html", code=500, message="Something went wrong on our end."), 500


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def create_tables():
    """Create database tables if they do not already exist."""
    with app.app_context():
        db.create_all()


# Create the tables at import time so the app also works when started by a
# production WSGI server (e.g. "gunicorn app:app"), which never runs the
# "__main__" block below.
create_tables()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

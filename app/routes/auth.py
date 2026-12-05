from flask import Blueprint, request, redirect, url_for, render_template, flash, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models import User

auth_bp = Blueprint("auth", __name__)


def _get_data():
    """Supports both HTML form submissions and JSON payloads."""
    if request.is_json:
        return request.get_json() or {}
    return request.form


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect("/dashboard")

    if request.method == "POST":
        data = _get_data()
        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        home_currency = (data.get("home_currency") or "INR").strip().upper()

        if not name or not email or not password:
            if request.is_json:
                return jsonify({"error": "Name, email, and password are required."}), 400
            flash("Name, email, and password are required.", "danger")
            return redirect(url_for("auth.signup"))

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            if request.is_json:
                return jsonify({"error": "Email is already registered."}), 409
            flash("Email is already registered. Please log in.", "warning")
            return redirect(url_for("auth.login"))

        new_user = User(
            name=name,
            email=email,
            home_currency=home_currency or "INR",
        )
        new_user.set_password(password)

        db.session.add(new_user)
        db.session.commit()

        if request.is_json:
            return jsonify({"message": "Account created successfully.", "user_id": new_user.user_id}), 201

        flash("Account created! Please log in.", "success")
        return redirect(url_for("auth.login"))

    return "<h1>Sign Up</h1><p>Send a POST request with name, email, password, and home_currency.</p>"


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect("/dashboard")

    if request.method == "POST":
        data = _get_data()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            if request.is_json:
                return jsonify({"error": "Invalid email or password."}), 401
            flash("Invalid email or password.", "danger")
            return redirect(url_for("auth.login"))

        login_user(user)

        if request.is_json:
            return jsonify({"message": "Logged in successfully.", "user_id": user.user_id}), 200

        return redirect("/dashboard")

    return "<h1>Log In</h1><p>Send a POST request with email and password.</p>"


@auth_bp.route("/logout", methods=["GET"])
@login_required
def logout():
    logout_user()
    if request.is_json:
        return jsonify({"message": "Logged out successfully."}), 200
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        data = _get_data()
        name = (data.get("name") or "").strip()
        home_currency = (data.get("home_currency") or "").strip().upper()
        new_password = data.get("password") or ""

        if name:
            current_user.name = name
        if home_currency:
            current_user.home_currency = home_currency
        if new_password:
            current_user.set_password(new_password)

        db.session.commit()

        if request.is_json:
            return jsonify({
                "message": "Profile updated.",
                "user": {
                    "user_id": current_user.user_id,
                    "name": current_user.name,
                    "email": current_user.email,
                    "home_currency": current_user.home_currency,
                },
            }), 200

        flash("Profile updated successfully.", "success")
        return redirect(url_for("auth.profile"))

    if request.is_json:
        return jsonify({
            "user_id": current_user.user_id,
            "name": current_user.name,
            "email": current_user.email,
            "home_currency": current_user.home_currency,
        }), 200

    return (
        f"<h1>Profile: {current_user.name}</h1>"
        f"<p>Email: {current_user.email} | Currency: {current_user.home_currency}</p>"
    )

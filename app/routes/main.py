from flask import Blueprint, jsonify, render_template
from flask_login import login_required
from sqlalchemy import inspect
from app import db

main_bp = Blueprint("main", __name__)

@main_bp.route("/")
def index():
    return render_template("index.html")

@main_bp.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")

@main_bp.route("/health")
def health():
    tables = inspect(db.engine).get_table_names()
    return jsonify({"status": "ok", "tables_created": tables, "count": len(tables)})

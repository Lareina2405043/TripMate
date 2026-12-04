from flask import Blueprint, jsonify, render_template
from sqlalchemy import inspect
from app import db

main_bp = Blueprint("main", __name__)

@main_bp.route("/")
def index():
    return render_template("index.html")

@main_bp.route("/health")
def health():
    tables = inspect(db.engine).get_table_names()
    return jsonify({"status": "ok", "tables_created": tables, "count": len(tables)})

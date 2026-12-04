from flask import Blueprint, jsonify
from sqlalchemy import inspect
from app import db

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    return "<h1>TripMate Skeleton Running</h1><p>Visit <a href='/health'>/health</a> to verify database tables.</p>"


@main_bp.route("/health")
def health():
    tables = inspect(db.engine).get_table_names()
    return jsonify({"status": "ok", "tables_created": tables, "count": len(tables)})

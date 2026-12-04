from app import create_app, db
from app.models import Category

DEFAULT_CATEGORIES = [
    "Food",
    "Transport",
    "Accommodation",
    "Activities",
    "Shopping",
    "Miscellaneous",
]

app = create_app()

with app.app_context():
    for name in DEFAULT_CATEGORIES:
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name))
    db.session.commit()
    print("Seeded default categories:", [c.name for c in Category.query.all()])

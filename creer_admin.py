from datetime import datetime
from getpass import getpass
from werkzeug.security import generate_password_hash
from app import Role, create_app
from models import Utilisateur, db

with create_app().app_context():
    admin = Utilisateur(
        email=input("Email : "),
        nom=input("Nom : "),
        password_hash=generate_password_hash(getpass("Mot de passe : ")),
        role=Role.ADMIN,
        date_creation=datetime.utcnow(),
    )
    db.session.add(admin)
    db.session.commit()
    print("Admin créé.")
from datetime import datetime

from app import create_app
from models import Produit, db

PRODUITS = [
    ("Clavier sans fil", "Clavier compact, touches silencieuses", "Informatique", 49.90, 25),
    ("Souris ergonomique", "Souris verticale, six boutons", "Informatique", 34.90, 40),
    ("Casque audio", "Casque Bluetooth, 30 heures d'autonomie", "Audio", 89.00, 15),
    ("Enceinte portable", "Petite enceinte étanche", "Audio", 59.00, 0),
    ("Lampe de bureau", "Lampe LED à intensité réglable", "Maison", 29.90, 12),
]

with create_app().app_context():
    for nom, description, categorie, prix, stock in PRODUITS:
        if Produit.query.filter_by(nom=nom).first():
            print(f"Déjà présent : {nom}")
            continue
        db.session.add(Produit(
            nom=nom,
            description=description,
            categorie=categorie,
            prix=prix,
            quantite_stock=stock,
            date_creation=datetime.utcnow(),
        ))
        print(f"Ajouté : {nom}")
    db.session.commit()

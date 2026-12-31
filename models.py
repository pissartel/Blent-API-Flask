from pathlib import Path

from flask_sqlalchemy import SQLAlchemy

CHEMIN_BASE = Path(__file__).parent / "digimarket.db"

db = SQLAlchemy()


def configurer_base(app):
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{CHEMIN_BASE}"
    db.init_app(app)


class Utilisateur(db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    nom = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False)  
    date_creation = db.Column(db.DateTime, nullable=False)
    commandes = db.relationship("Commande", backref="utilisateur", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "nom": self.nom,
            "role": self.role,
            "date_creation": self.date_creation.isoformat(),
        }



class Produit(db.Model):
    __tablename__ = "product"

    id = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    categorie = db.Column(db.String(50), nullable=False)
    prix = db.Column(db.Float, nullable=False)
    quantite_stock = db.Column(db.Integer)
    date_creation = db.Column(db.DateTime, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "nom": self.nom,
            "description": self.description,
            "categorie": self.categorie,
            "prix": self.prix,
            "quantite_stock": self.quantite_stock,
            "date_creation": self.date_creation.isoformat() 
        }
    
    def update_from_dict(self, data):
            for field in ["nom", "prix", "description", "categorie", "quantite_stock"]:
                if field in data:
                    setattr(self, field, data[field])
    
    def update_stock(self, quantite):
        if quantite < 0 and abs(quantite) > self.quantite_stock:
            raise ValueError("Stock insuffisant pour cette opération.")
        self.quantite_stock += quantite



class Commande(db.Model):
    __tablename__ = "order"

    id = db.Column(db.Integer, primary_key=True)
    utilisateur_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    date_commande = db.Column(db.DateTime, nullable=False)
    adresse_livraison = db.Column(db.String(200), nullable=False)
    statut = db.Column(db.String(20), nullable=False, default="en_attente")
    
    lignes = db.relationship("LigneCommande")

    def to_dict(self):
        return {
            "id": self.id,
            "utilisateur_id": self.utilisateur_id,
            "date_commande": self.date_commande.isoformat(),
            "adresse_livraison": self.adresse_livraison,
            "statut": self.statut,
            "lignes": [ligne.to_dict() for ligne in self.lignes]
        }


class LigneCommande(db.Model):

    __tablename__ = "order_item"

    id = db.Column(db.Integer, primary_key=True)
    commande_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    produit_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    quantite = db.Column(db.Integer, nullable=False)
    prix_unitaire = db.Column(db.Float, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "commande_id": self.commande_id,
            "produit_id": self.produit_id,
            "quantite": self.quantite,
            "prix_unitaire": self.prix_unitaire
        }

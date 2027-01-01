from flask import Flask, jsonify, request
from datetime import datetime
from enum import StrEnum
from models import Produit, Commande, LigneCommande, configurer_base, db
from werkzeug.security import generate_password_hash, check_password_hash
from routes.produits import produits_bp
from routes.auth import auth_bp
from routes.commandes import commandes_bp
from securite import Role, check_fields, get_token

def create_app():
    app = Flask(__name__)
    app.register_blueprint(produits_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(commandes_bp)
    configurer_base(app)
 
    @app.errorhandler(404)
    def not_found(error):
        return jsonify(error="Ressource introuvable"), 404

    return app
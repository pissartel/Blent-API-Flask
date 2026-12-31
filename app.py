from flask import Flask, jsonify, request
from datetime import datetime, timedelta
import os
from enum import StrEnum

import jwt
from dotenv import load_dotenv
from models import Produit, Utilisateur, Commande, LigneCommande, configurer_base, db

from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()
JWT_SECRET = os.environ["JWT_SECRET"]

class StatutCommande(StrEnum):
    EN_ATTENTE = "en_attente"
    VALIDEE = "validée"
    EXPEDIEE = "expédiée"
    ANNULEE = "annulée"

TRANSITIONS = {
    StatutCommande.EN_ATTENTE: [StatutCommande.VALIDEE, StatutCommande.ANNULEE],
    StatutCommande.VALIDEE: [StatutCommande.EXPEDIEE, StatutCommande.ANNULEE],
    StatutCommande.EXPEDIEE: [],
    StatutCommande.ANNULEE: [],
}

class Role(StrEnum):
    ADMIN = "admin"
    CLIENT = "client"

def create_app():
    app = Flask(__name__)
    configurer_base(app)

    @app.route('/api/auth/register', methods=['POST'])
    def register():
        try:
            body = request.get_json()
            if not check_fields(body, {'email', 'mot_de_passe', 'nom'}):
                return jsonify({'error': "Missing fields."}), 400

            existing_user = Utilisateur.query.filter_by(email=body['email']).first()
            if existing_user:
                return jsonify({'error': "Utilisateur déjà existant."}), 409

            password_hash=generate_password_hash(body['mot_de_passe'])

            new_user = Utilisateur(
                email=body['email'],
                password_hash=password_hash,    
                nom=body['nom'],
                role=Role.CLIENT,
                date_creation=datetime.utcnow()
            )
            db.session.add(new_user)
            db.session.commit()

            return jsonify({}), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/auth/login', methods=['POST'])
    def login():
        try:
            body = request.get_json()
            if not check_fields(body, {'email', 'mot_de_passe'}):
                return jsonify({'error': "Missing fields."}), 400
            user = Utilisateur.query.filter_by(email=body['email']).first()
            if not user:
                return jsonify({'error': "Utilisateur non trouvé."}), 404
            if not check_password_hash(user.password_hash, body['mot_de_passe']):
                return jsonify({'error': "Mot de passe incorrect."}), 401
            return jsonify({'token': create_token(user.id, user.role)}), 200
        
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.errorhandler(404)
    def not_found(error):
        return jsonify(error="Ressource introuvable"), 404
    
    @app.route('/api/produits', methods=['GET'])
    def get_produits():
        search = request.args.get("search", "").lower()
        produits = db.session.query(Produit).all()
        resultats = [produit for produit in produits
            if search in produit.nom.lower()
            or search in produit.description.lower()
            or search in produit.categorie.lower()
        ]
        return jsonify([p.to_dict() for p in resultats]), 200

    @app.route('/api/produits/<int:produit_id>', methods=['GET'])
    def get_produit(produit_id):
        produit = db.session.get(Produit, produit_id)
        if produit:
            return jsonify(produit.to_dict()), 200
        else:
            return jsonify({"error": "Produit non trouvé."}), 404
        
    @app.route('/api/produits', methods=['POST'])
    def create_produit():
        body = request.get_json()
        if not token_check(request):
                    return jsonify({"error": "Unauthorized"}), 401
        if not check_fields(body, {'nom', 'prix', 'description', 'categorie', 'quantite_stock'}):
            return jsonify({'error': "Missing fields."}), 400
        if not valeurs_valides(body):
            return jsonify({'error': "Valeurs invalides."}), 400
        
        new_produit = Produit(
            nom=body['nom'],
            prix=body['prix'],
            description=body['description'],
            categorie=body['categorie'],
            quantite_stock=body['quantite_stock'],
            date_creation=datetime.utcnow()
        )
        db.session.add(new_produit)
        db.session.commit()
        return jsonify(new_produit.to_dict()), 201

    @app.route('/api/produits/<int:produit_id>', methods=['PUT'])
    def update_produit(produit_id):
        body = request.get_json()
        produit = db.session.get(Produit, produit_id)
        if not token_check(request):
                    return jsonify({"error": "Unauthorized"}), 401
        if not produit:
            return jsonify({"error": "Produit non trouvé."}), 404
        if not check_fields(body, {'nom', 'prix'}):
            return jsonify({'error': "Missing fields."}), 400
        if not valeurs_valides(body):
            return jsonify({'error': "Valeurs invalides."}), 400
        produit.update_from_dict(body)
        db.session.commit()
        
        return jsonify(produit.to_dict()), 200

    @app.route('/api/produits/<int:produit_id>', methods=['DELETE'])
    def delete_produit(produit_id):     
        if not token_check(request):
                    return jsonify({"error": "Unauthorized"}), 401
        produit = db.session.get(Produit, produit_id)
        if not produit:
            return jsonify({"error": "Produit non trouvé."}), 404
        
        db.session.delete(produit)
        db.session.commit()
        
        return jsonify({}), 204

    @app.route('/api/commandes', methods=['GET'])
    def get_commandes():
        token = get_token(request)
        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        commandes = db.session.query(Commande).all()
        if token['role'] == Role.ADMIN:
            return jsonify([commande.to_dict() for commande in commandes]), 200
        else:
            user_commandes = [commande.to_dict() for commande in commandes if commande.utilisateur_id == token['user']]
            return jsonify(user_commandes), 200

    @app.route('/api/commandes/<int:commande_id>', methods=['GET'])
    def get_commande(commande_id):
        token = get_token(request)
        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        
        commandes = db.session.query(Commande).all()
        
        if token['role'] == Role.CLIENT:
            commande = db.session.query(Commande).filter(Commande.id == commande_id, Commande.utilisateur_id == token['user']).first()
        else:
            commande = db.session.query(Commande).filter(Commande.id == commande_id).first()
        if commande:
            return jsonify(commande.to_dict()), 200
        else:
            return jsonify({"error": "Commande non trouvée."}), 404

    @app.route('/api/commandes', methods=['POST'])
    def create_commande():
        body = request.get_json()
        token = get_token(request)

        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        if not check_fields(body, {'lignes', 'adresse_livraison'}):
            return jsonify({'error': "Missing fields."}), 400
        
        lignes = body['lignes']
        if not isinstance(lignes, list) or len(lignes) == 0:
            return jsonify({'error': "Lignes de commande invalides."}), 400
        if not all(check_fields(ligne, {'produit_id', 'quantite'}) for ligne in lignes):
            return jsonify({'error': "Missing fields in lignes."}), 400

        client_produits = []

        for ligne in lignes:
            produit = db.session.get(Produit, ligne['produit_id'])
            if not produit:
                return jsonify({"error": f"Produit avec id {ligne['produit_id']} non trouvé."}), 404
            if type(ligne['quantite']) is not int or ligne['quantite'] <= 0:
                return jsonify({"error": f"Quantité invalide pour le produit {produit.nom}."}), 400
            if produit.quantite_stock < ligne['quantite']:
                return jsonify({"error": f"Stock insuffisant pour le produit {produit.nom}."}), 409
            client_produits.append(produit)
        
        commandes = db.session.query(Commande).all()
        
        new_commande = Commande(
            utilisateur_id=token['user'],
            adresse_livraison=body['adresse_livraison'],
            date_commande=datetime.utcnow(),
            lignes=[
                LigneCommande(
                    produit_id=produit.id,
                    quantite=ligne['quantite'],
                    prix_unitaire=produit.prix
                )
                for produit, ligne in zip(client_produits, lignes)
            ]
        )
        db.session.add(new_commande)
        db.session.commit()
        commandes.append(new_commande)
        return jsonify(new_commande.to_dict()), 201

    @app.route('/api/commandes/<int:commande_id>', methods=['PATCH'])
    def update_statut_commande(commande_id):
        body = request.get_json()
        token = get_token(request)
        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        if not check_fields(body, {'statut'}):
            return jsonify({'error': "Missing fields."}), 400
        if token['role'] == Role.CLIENT:
            return jsonify({"error": "Unauthorized"}), 401

        commande = db.session.get(Commande, commande_id)

        if not commande:
            return jsonify({"error": "Commande non trouvée."}), 404

        if commande and token['role'] == Role.CLIENT and commande.utilisateur_id != token['user']:
            commande = None
        try:    
            nouveau_statut = StatutCommande(body['statut'])
        except ValueError:
            return jsonify({"error": "Statut invalide."}), 400  

        if nouveau_statut not in TRANSITIONS[commande.statut]:
            return jsonify({"error": "Changement de statut impossible."}), 409
        
        if nouveau_statut == StatutCommande.VALIDEE:
            for ligne in commande.lignes:
                produit = db.session.get(Produit, ligne.produit_id)
                if not produit or produit.quantite_stock < ligne.quantite:
                    db.session.rollback()
                    return jsonify({"error": "Stock insuffisant."}), 409
                produit.update_stock(-ligne.quantite)

        if nouveau_statut == StatutCommande.ANNULEE and commande.statut == StatutCommande.VALIDEE:
            for ligne in commande.lignes:
                produit = db.session.get(Produit, ligne.produit_id)
                if produit:
                    produit.update_stock(ligne.quantite)
        commande.statut = nouveau_statut
        db.session.commit()
        return jsonify(commande.to_dict()), 200
        
    @app.route('/api/commandes/<int:commande_id>/lignes', methods=['GET'])
    def get_lignes_commande(commande_id):
        token = get_token(request)
        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        if token['role'] == Role.CLIENT:
            commande = db.session.query(Commande).filter(Commande.id == commande_id, Commande.utilisateur_id == token['user']).first()
        else:   
            commande = db.session.query(Commande).filter(Commande.id == commande_id).first()
        if not commande:
            return jsonify({"error": "Commande non trouvée."}), 404
        return jsonify([ligne.to_dict() for ligne in commande.lignes]), 200

    def create_token(user, role: Role):
        token = jwt.encode(
            {
                "exp": datetime.utcnow() + timedelta(hours=1),
                "user": user,
                "role": role
            },
            JWT_SECRET,
            algorithm="HS256"
        )
        return token
    
    def check_fields(data, required_fields):
        return all(field in data for field in required_fields)

    def valeurs_valides(data):
        for champ in ['nom', 'description', 'categorie']:
            if champ in data and not isinstance(data[champ], str):
                return False
        if 'prix' in data and (type(data['prix']) not in (int, float) or data['prix'] < 0):
            return False
        if 'quantite_stock' in data and (type(data['quantite_stock']) is not int or data['quantite_stock'] < 0):
            return False
        return True

    def token_check(request):
        entete = request.headers.get("Authorization", "")
        if not entete.startswith("Bearer "):
            return False
        token = entete.removeprefix("Bearer ")
        try:
            content = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
            return content.get("role") == Role.ADMIN
        except jwt.ExpiredSignatureError:
            return False
        except jwt.InvalidTokenError:
            return False

    def get_token(request):
        entete = request.headers.get("Authorization", "")
        if not entete.startswith("Bearer "):
            return None
        token = entete.removeprefix("Bearer ")
        try:
            return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        except jwt.InvalidTokenError:
            return None

    return app
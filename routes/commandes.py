from datetime import datetime
from enum import StrEnum

from flask import Blueprint, jsonify, request

from models import Commande, LigneCommande, Produit, db
from securite import Role, check_fields, get_token
from vues import commande_json, ligne_json

commandes_bp = Blueprint("commandes", __name__, url_prefix="/api/commandes")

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


@commandes_bp.route('', methods=['GET'])
def get_commandes():
    token = get_token(request)
    if not token:
        return jsonify({"error": "Unauthorized"}), 401
    commandes = db.session.query(Commande).all()
    if token['role'] == Role.ADMIN:
        return jsonify([commande_json(commande) for commande in commandes]), 200
    else:
        user_commandes = [commande_json(commande) for commande in commandes if commande.utilisateur_id == token['user']]
        return jsonify(user_commandes), 200

@commandes_bp.route('/<int:commande_id>', methods=['GET'])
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
        return jsonify(commande_json(commande)), 200
    else:
        return jsonify({"error": "Commande non trouvée."}), 404

@commandes_bp.route('', methods=['POST'])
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
    return jsonify(commande_json(new_commande)), 201

@commandes_bp.route('/<int:commande_id>', methods=['PATCH'])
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
    return jsonify(commande_json(commande)), 200
    
@commandes_bp.route('/<int:commande_id>/lignes', methods=['GET'])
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
    return jsonify([ligne_json(ligne) for ligne in commande.lignes]), 200

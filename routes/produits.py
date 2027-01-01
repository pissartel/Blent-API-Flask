from datetime import datetime

from flask import Blueprint, jsonify, request

from models import Produit, db
from securite import check_fields, token_check, valeurs_valides
from vues import produit_json

produits_bp = Blueprint("produits", __name__, url_prefix="/api/produits")
   
@produits_bp.route('', methods=['GET'])
def get_produits():
    search = request.args.get("search", "").lower()
    produits = db.session.query(Produit).all()
    resultats = [produit for produit in produits
        if search in produit.nom.lower()
        or search in produit.description.lower()
        or search in produit.categorie.lower()
    ]
    return jsonify([produit_json(p) for p in resultats]), 200

@produits_bp.route('/<int:produit_id>', methods=['GET'])
def get_produit(produit_id):
    produit = db.session.get(Produit, produit_id)
    if produit:
        return jsonify(produit_json(produit)), 200
    else:
        return jsonify({"error": "Produit non trouvé."}), 404
    
@produits_bp.route('', methods=['POST'])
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
    return jsonify(produit_json(new_produit)), 201

@produits_bp.route('/<int:produit_id>', methods=['PUT'])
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
    
    return jsonify(produit_json(produit)), 200

@produits_bp.route('/<int:produit_id>', methods=['DELETE'])
def delete_produit(produit_id):     
    if not token_check(request):
                return jsonify({"error": "Unauthorized"}), 401
    produit = db.session.get(Produit, produit_id)
    if not produit:
        return jsonify({"error": "Produit non trouvé."}), 404
    
    db.session.delete(produit)
    db.session.commit()
    
    return jsonify({}), 204

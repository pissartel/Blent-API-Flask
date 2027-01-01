from datetime import datetime

from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from models import Utilisateur, db
from securite import Role, check_fields, create_token

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

@auth_bp.route('/register', methods=['POST'])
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

@auth_bp.route('/login', methods=['POST'])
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

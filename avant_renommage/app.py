from flask import Flask, jsonify, request
from datetime import datetime, timedelta
import uuid
from enum import StrEnum  # Python 3.11+

import jwt

JWT_SECRET = "d3fb12750c2eff92120742e1b334479e"
bdd = {}


class Produit:
    def __init__(self, name, price, description, category, stock):
        self.id = str(uuid.uuid4())
        self.name = name
        self.price = price
        self.description = description
        self.category = category
        self.stock = stock

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "price": self.price,
            "description": self.description,
            "category": self.category,
            "stock": self.stock
        }
    
    @staticmethod
    def from_dict(data):
        return Produit(
            name=data.get("name"),
            price=data.get("price"),
            description=data.get("description"),
            category=data.get("category"),
            stock=data.get("stock")
        )

    def update_from_dict(self, data):
        for field in ["name", "price", "description", "category", "stock"]:
            if field in data:
                setattr(self, field, data[field])

    def update_stock(self, quantity):
        if quantity < 0 and abs(quantity) > self.stock:
            raise ValueError("Stock insuffisant pour cette opération.")
        self.stock += quantity

class Commande:
    def __init__(self, user_id: str, lignes : list[LigneCommande], address: str, total_price: float, date: datetime):
        self.id = str(uuid.uuid4())
        self.user_id = user_id
        self.lignes = lignes
        self.address = address
        self.total_price = total_price
        self.date = date
        self.status = StatutCommande.EN_ATTENTE  # Statut initial de la commande

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "lignes": [ligne.to_dict() for ligne in self.lignes],
            "address": self.address,
            "total_price": self.total_price,
            "date": self.date.isoformat(),
            "status": self.status
        }

    def update_status(self, new_status: StatutCommande):
        self.status = new_status

class LigneCommande:
    def __init__(self,  product_id: str, quantity: int):
        self.id = str(uuid.uuid4())
        self.product_id = product_id
        self.quantity = quantity

    def to_dict(self):
        return {
            "id": self.id,
            "product_id": self.product_id,
            "quantity": self.quantity
        }

    def from_dict(data):
        return LigneCommande(
            product_id=data.get("product_id"),
            quantity=data.get("quantity")
        )

class StatutCommande(StrEnum):
    EN_ATTENTE = "en_attente"
    VALIDEE = "validee"
    EXPEDIEE = "expediee"
    LIVREE = "livree"
    ANNULEE = "annulee"

produits = [ Produit("Produit A", 10.0, "Description du produit A", "Catégorie 1", 100),
            Produit("Produit B", 20.0, "Description du produit B", "Catégorie 2", 200)
 ]

class Role(StrEnum):
    ADMIN = "admin"
    CLIENT = "client"

commandes = []

def create_app():
    app = Flask(__name__)

    @app.route('/api/auth/register', methods=['POST'])
    def register():
        try:
            body = request.get_json()
            if not check_fields(body, {'mail', 'password', 'name', 'age', 'city'}):
                return jsonify({'error': "Missing fields."}), 400
        
            bdd[body['mail']] = {
                "password": body['password'],
                "name": body['name'],       
                "age": body['age'],
                "city": body['city'],
                "role": Role.CLIENT
            }

            return jsonify({}), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    # Ajoute tes routes ici.
    @app.route('/api/auth/login', methods=['POST'])
    def login():
        try:
            body = request.get_json()
            if not check_fields(body, {'mail', 'password'}):
                return jsonify({'error': "Missing fields."}), 400
            if body['mail'] not in bdd:
                return jsonify({'error': "Utilisateur non trouvé."}), 404
            if bdd[body['mail']]['password'] != body['password']:
                return jsonify({'error': "Mot de passe incorrect."}), 401

            return jsonify({'token': create_token(body["mail"], Role.CLIENT)}), 200
        
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.errorhandler(404)
    def not_found(error):
        return jsonify(error="Ressource introuvable"), 404

    @app.route('/auth', methods=["POST"])
    def generate_token():
        body = request.get_json()
        if body and body.get("password", "") == "blent":
            token = create_token("blentie", Role.ADMIN)
            return jsonify({"token": token}), 200
        else:
            return jsonify({"error": "Mot de passe invalide."}), 401

    # Récupérer la liste des produits (GET /api/produits)
    @app.route('/api/produits', methods=['GET'])
    def get_produits():
        search = request.args.get("search", "").lower()
        resultats = [produit for produit in produits
            if search in produit.name.lower()
            or search in produit.description.lower()
            or search in produit.category.lower()
        ]
        return jsonify([p.to_dict() for p in resultats]), 200

    # Récupérer un produit spécifique (GET /api/produits/{id})
    @app.route('/api/produits/<string:produit_id>', methods=['GET'])
    def get_produit(produit_id):
        produit = next((p for p in produits if p.id == produit_id), None)
        if produit:
            return jsonify(produit.to_dict()), 200
        else:
            return jsonify({"error": "Produit non trouvé."}), 404
        
    # Créer un nouveau produit (POST /api/produits) - Admin uniquement
    @app.route('/api/produits', methods=['POST'])
    def create_produit():
        body = request.get_json()
        if not token_check(request):
                    return jsonify({"error": "Unauthorized"}), 401
        if not check_fields(body, {'name', 'price', 'description', 'category', 'stock'}):
            return jsonify({'error': "Missing fields."}), 400
        new_produit = Produit(
            name=body['name'],
            price=body['price'],
            description=body['description'],
            category=body['category'],
            stock=body['stock']
        )
        produits.append(new_produit)
        return jsonify(new_produit.to_dict()), 201

    # Modifier un produit existant (PUT /api/produits/{id}) - Admin uniquement
    @app.route('/api/produits/<string:produit_id>', methods=['PUT'])
    def update_produit(produit_id):
        body = request.get_json()
        produit = next((p for p in produits if p.id == produit_id), None)
        if not token_check(request):
                    return jsonify({"error": "Unauthorized"}), 401
        if not produit:
            return jsonify({"error": "Produit non trouvé."}), 404
        if not check_fields(body, {'name', 'price'}):
            return jsonify({'error': "Missing fields."}), 400
        
        produit.update_from_dict(body)
        
        return jsonify(produit.to_dict()), 200

    # Supprimer un produit (DELETE /api/produits/{id}) - Admin uniquement
    @app.route('/api/produits/<string:produit_id>', methods=['DELETE'])
    def delete_produit(produit_id):     
        if not token_check(request):
                    return jsonify({"error": "Unauthorized"}), 401
        produit = next((p for p in produits if p.id == produit_id), None)
        if not produit:
            return jsonify({"error": "Produit non trouvé."}), 404
        
        produits.remove(produit)        
        
        return jsonify({}), 204

    # Récupérer la liste des commandes (GET /api/commandes) - Admin voit tout, client voit ses commandes
    @app.route('/api/commandes', methods=['GET'])
    def get_commandes():
        token = get_token(request)
        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        if token['role'] == Role.ADMIN:
            return jsonify([commande.to_dict() for commande in commandes]), 200
        else:
            user_commandes = [commande.to_dict() for commande in commandes if commande.user_id == token['user']]
            return jsonify(user_commandes), 200

    # Récupérer une commande spécifique (GET /api/commandes/{id})
    @app.route('/api/commandes/<string:commande_id>', methods=['GET'])
    def get_commande(commande_id):
        token = get_token(request)
        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        if token['role'] == Role.CLIENT:
            commande = next((c for c in commandes if c.id == commande_id and c.user_id == token['user']), None)
        else:
            commande = next((c for c in commandes if c.id == commande_id), None)
        if commande:
            return jsonify(commande.to_dict()), 200
        else:
            return jsonify({"error": "Commande non trouvée."}), 404

    # Créer une nouvelle commande (POST /api/commandes)
    @app.route('/api/commandes', methods=['POST'])
    def create_commande():
        body = request.get_json()
        token = get_token(request)

        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        if not check_fields(body, {'lignes', 'address'}):
            return jsonify({'error': "Missing fields."}), 400
        
        lignes = body['lignes']
        if not isinstance(lignes, list) or len(lignes) == 0:
            return jsonify({'error': "Lignes de commande invalides."}), 400
        if not all(check_fields(ligne, {'product_id', 'quantity'}) for ligne in lignes):
            return jsonify({'error': "Missing fields in lignes."}), 400

        client_produits = []

        for ligne in lignes:
            produit = next((p for p in produits if p.id == ligne['product_id']), None)
            if not produit:
                return jsonify({"error": f"Produit avec id {ligne['product_id']} non trouvé."}), 404
            if ligne['quantity'] <= 0:
                return jsonify({"error": f"Quantité invalide pour le produit {produit.name}."}), 400
            if produit.stock < ligne['quantity']:
                return jsonify({"error": f"Stock insuffisant pour le produit {produit.name}."}), 409
            client_produits.append(produit)
        
        total_price = sum(produit.price * ligne['quantity'] for produit, ligne in zip(client_produits, lignes))
        
        new_commande = Commande(
        user_id=token['user'],
        lignes=[LigneCommande.from_dict(ligne) for ligne in body['lignes']],
        address=body['address'],
        total_price=total_price,
        date=datetime.utcnow()
        )
        commandes.append(new_commande)
        return jsonify(new_commande.to_dict()), 201

    # Modifier le statut d'une commande (PATCH /api/commandes/{id}) - Admin uniquement
    @app.route('/api/commandes/<string:commande_id>', methods=['PATCH'])
    def update_statut_commande(commande_id):
        body = request.get_json()
        if not token_check(request):
                    return jsonify({"error": "Unauthorized"}), 401
        if not check_fields(body, {'status'}):
            return jsonify({'error': "Missing fields."}), 400
        commande = next((c for c in commandes if c.id == commande_id), None)
        if not commande:
            return jsonify({"error": "Commande non trouvée."}), 404
        try:    
            new_status = StatutCommande(body['status'])
        except ValueError:
            return jsonify({"error": "Statut invalide."}), 400  
        if new_status == StatutCommande.VALIDEE and commande.status == StatutCommande.EN_ATTENTE:            
            for ligne in commande.lignes:
                produit = next((p for p in produits if p.id == ligne.product_id), None)
                if not produit or produit.stock < ligne.quantity:
                    return jsonify({"error": "Stock insuffisant."}), 409
            for ligne in commande.lignes:
                produit = next((p for p in produits if p.id == ligne.product_id), None)
                produit.update_stock(-ligne.quantity)

        commande.update_status(new_status)
        return jsonify(commande.to_dict()), 200
        
    # Consulter les lignes d'une commande (GET /api/commandes/{id}/lignes)
    @app.route('/api/commandes/<string:commande_id>/lignes', methods=['GET'])
    def get_lignes_commande(commande_id):
        token = get_token(request)
        if not token:
            return jsonify({"error": "Unauthorized"}), 401
        if token['role'] == Role.CLIENT:
            commande = next((c for c in commandes if c.id == commande_id and c.user_id == token['user']), None)
        else:   
            commande = next((c for c in commandes if c.id == commande_id), None)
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
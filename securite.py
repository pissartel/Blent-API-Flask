from datetime import datetime, timedelta
from enum import StrEnum
import os

import jwt
from dotenv import load_dotenv

load_dotenv()
JWT_SECRET = os.environ["JWT_SECRET"]   

class Role(StrEnum):
    ADMIN = "admin"
    CLIENT = "client"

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

def get_token(request):
        entete = request.headers.get("Authorization", "")
        if not entete.startswith("Bearer "):
            return None
        token = entete.removeprefix("Bearer ")
        try:
            return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        except jwt.InvalidTokenError:
            return None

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
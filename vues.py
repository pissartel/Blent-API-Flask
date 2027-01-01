"""Vues : transforment les objets de la base en dictionnaires pour le JSON."""

def utilisateur_json(utilisateur):
    return {
        "id": utilisateur.id,
        "email": utilisateur.email,
        "nom": utilisateur.nom,
        "role": utilisateur.role,
        "date_creation": utilisateur.date_creation.isoformat(),
    }


def produit_json(produit):
    return {
        "id": produit.id,
        "nom": produit.nom,
        "description": produit.description,
        "categorie": produit.categorie,
        "prix": produit.prix,
        "quantite_stock": produit.quantite_stock,
        "date_creation": produit.date_creation.isoformat(),
    }


def ligne_json(ligne):
    return {
        "id": ligne.id,
        "commande_id": ligne.commande_id,
        "produit_id": ligne.produit_id,
        "quantite": ligne.quantite,
        "prix_unitaire": ligne.prix_unitaire,
    }


def commande_json(commande):
    return {
        "id": commande.id,
        "utilisateur_id": commande.utilisateur_id,
        "date_commande": commande.date_commande.isoformat(),
        "adresse_livraison": commande.adresse_livraison,
        "statut": commande.statut,
        "lignes": [ligne_json(ligne) for ligne in commande.lignes],
    }
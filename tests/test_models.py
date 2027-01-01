"""Tests de models.py, sur une copie de digimarket.db.

La vraie base n'est jamais modifiée.
"""

import importlib
import shutil
from datetime import datetime

import pytest
from flask import Flask
from sqlalchemy.exc import IntegrityError

from vues import commande_json, ligne_json, produit_json, utilisateur_json


@pytest.fixture
def models(tmp_path, monkeypatch):
    """models.py relié à une copie de la base, dans une application de test."""
    module = importlib.import_module("models")
    copie = tmp_path / "digimarket.db"
    shutil.copy(module.CHEMIN_BASE, copie)
    monkeypatch.setattr(module, "CHEMIN_BASE", copie)
    app = Flask("test_models")
    module.configurer_base(app)
    with app.app_context():
        # La copie repart de zéro, même si la vraie base contient des données.
        for table in ("order_item", '"order"', "product", "user"):
            module.db.session.execute(module.db.text(f"DELETE FROM {table}"))
        module.db.session.commit()
        yield module
        module.db.session.remove()
        module.db.engine.dispose()


def creer_produit(models, **champs):
    valeurs = {
        "nom": "Clavier",
        "description": "Clavier sans fil",
        "categorie": "Informatique",
        "prix": 49.9,
        "quantite_stock": 5,
        "date_creation": datetime(2026, 1, 2, 3, 4, 5),
    }
    return models.Produit(**{**valeurs, **champs})


def creer_utilisateur(models, **champs):
    valeurs = {
        "email": "alice@example.com",
        "password_hash": "hash-de-test",
        "nom": "Alice",
        "role": "client",
        "date_creation": datetime(2026, 1, 2, 3, 4, 5),
    }
    return models.Utilisateur(**{**valeurs, **champs})


def enregistrer(models, objet):
    """Enregistre l'objet, puis le relit depuis la base."""
    models.db.session.add(objet)
    models.db.session.commit()
    classe, identifiant = type(objet), objet.id
    models.db.session.expire_all()
    return models.db.session.get(classe, identifiant)


@pytest.fixture
def commande(models):
    """Une commande d'Alice avec deux lignes, enregistrée puis relue."""
    alice = enregistrer(models, creer_utilisateur(models))
    clavier = enregistrer(models, creer_produit(models))
    souris = enregistrer(models, creer_produit(models, nom="Souris", prix=20.0))
    commande = enregistrer(
        models,
        models.Commande(
            utilisateur_id=alice.id,
            date_commande=datetime(2026, 1, 2, 3, 4, 5),
            adresse_livraison="1 rue de Paris",
        ),
    )
    for produit, quantite in ((clavier, 2), (souris, 1)):
        enregistrer(
            models,
            models.LigneCommande(
                commande_id=commande.id,
                produit_id=produit.id,
                quantite=quantite,
                prix_unitaire=produit.prix,
            ),
        )
    return models.db.session.get(models.Commande, commande.id)


# --- Colonnes comparées aux tables de la base ---


CLASSES = ["Utilisateur", "Produit", "Commande", "LigneCommande"]


@pytest.mark.parametrize("nom_classe", CLASSES)
def test_colonnes_comme_dans_la_base(models, nom_classe):
    """Mêmes noms et mêmes types que la table."""
    table = getattr(models, nom_classe).__table__
    base = models.db.inspect(models.db.engine).get_columns(table.name)
    attendu = {c["name"]: str(c["type"]) for c in base}
    assert {c.name: str(c.type) for c in table.columns} == attendu
    # Un champ obligatoire dans la base l'est aussi dans la classe.
    # La classe peut être plus stricte que la base.
    obligatoires = {c["name"] for c in base if not c["nullable"]}
    assert obligatoires <= {c.name for c in table.columns if not c.nullable}


@pytest.mark.parametrize("nom_classe", CLASSES)
def test_cles_etrangeres_comme_dans_la_base(models, nom_classe):
    table = getattr(models, nom_classe).__table__
    base = models.db.inspect(models.db.engine).get_foreign_keys(table.name)
    attendu = {
        (cle["constrained_columns"][0], cle["referred_table"], "id") for cle in base
    }
    obtenu = {
        (cle.parent.name, cle.column.table.name, cle.column.name)
        for cle in table.foreign_keys
    }
    assert obtenu == attendu


# --- Produit ---


def test_produit_enregistre_et_relu(models):
    produit = enregistrer(models, creer_produit(models))
    assert isinstance(produit.id, int)
    assert produit.nom == "Clavier"
    assert produit.description == "Clavier sans fil"
    assert produit.categorie == "Informatique"
    assert produit.prix == 49.9
    assert produit.quantite_stock == 5
    assert produit.date_creation == datetime(2026, 1, 2, 3, 4, 5)


@pytest.mark.parametrize("champ", ["nom", "categorie", "prix", "date_creation"])
def test_produit_champ_obligatoire(models, champ):
    models.db.session.add(creer_produit(models, **{champ: None}))
    with pytest.raises(IntegrityError):
        models.db.session.commit()


def test_produit_json(models):
    produit = enregistrer(models, creer_produit(models))
    assert produit_json(produit) == {
        "id": produit.id,
        "nom": "Clavier",
        "description": "Clavier sans fil",
        "categorie": "Informatique",
        "prix": 49.9,
        "quantite_stock": 5,
        "date_creation": "2026-01-02T03:04:05",
    }


# --- Utilisateur ---


def test_utilisateur_enregistre_et_relu(models):
    utilisateur = enregistrer(models, creer_utilisateur(models))
    assert isinstance(utilisateur.id, int)
    assert utilisateur.email == "alice@example.com"
    assert utilisateur.password_hash == "hash-de-test"
    assert utilisateur.nom == "Alice"
    assert utilisateur.role == "client"
    assert utilisateur.date_creation == datetime(2026, 1, 2, 3, 4, 5)


def test_utilisateur_email_unique(models):
    enregistrer(models, creer_utilisateur(models))
    assert models.Utilisateur.__table__.columns["email"].unique
    models.db.session.add(creer_utilisateur(models, nom="Autre"))
    with pytest.raises(IntegrityError):
        models.db.session.commit()


def test_utilisateur_json_sans_mot_de_passe(models):
    utilisateur = enregistrer(models, creer_utilisateur(models))
    assert utilisateur_json(utilisateur) == {
        "id": utilisateur.id,
        "email": "alice@example.com",
        "nom": "Alice",
        "role": "client",
        "date_creation": "2026-01-02T03:04:05",
    }


def test_utilisateur_commandes(models, commande):
    """Relation « commandes » : les commandes de l'utilisateur."""
    alice = models.db.session.get(models.Utilisateur, commande.utilisateur_id)
    assert [c.id for c in alice.commandes] == [commande.id]


# --- Commande ---


def test_commande_enregistree_et_relue(commande):
    assert isinstance(commande.id, int)
    assert commande.date_commande == datetime(2026, 1, 2, 3, 4, 5)
    assert commande.adresse_livraison == "1 rue de Paris"
    # Statut par défaut, posé à l'enregistrement.
    assert commande.statut == "en_attente"


def test_commande_lignes(commande):
    """Relation « lignes » : les lignes de la commande."""
    assert sorted(ligne.quantite for ligne in commande.lignes) == [1, 2]


def test_commande_json(commande):
    resultat = commande_json(commande)
    lignes = resultat.pop("lignes")
    assert resultat == {
        "id": commande.id,
        "utilisateur_id": commande.utilisateur_id,
        "date_commande": "2026-01-02T03:04:05",
        "adresse_livraison": "1 rue de Paris",
        "statut": "en_attente",
    }
    assert sorted(ligne["prix_unitaire"] for ligne in lignes) == [20.0, 49.9]


# --- LigneCommande ---


def test_ligne_json(models, commande):
    lignes = models.LigneCommande.query.filter_by(quantite=2).all()
    assert len(lignes) == 1
    assert ligne_json(lignes[0]) == {
        "id": lignes[0].id,
        "commande_id": commande.id,
        "produit_id": lignes[0].produit_id,
        "quantite": 2,
        "prix_unitaire": 49.9,
    }

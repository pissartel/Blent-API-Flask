import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

import jwt
import pytest
from werkzeug.security import check_password_hash, generate_password_hash

import models
from app import create_app
from securite import JWT_SECRET

CHAMPS_PRODUIT = ["nom", "description", "categorie", "prix", "quantite_stock"]
CHAMPS_OBLIGATOIRES_PUT = ["nom", "prix"]


PRODUIT_A = {
    "id": 1,
    "nom": "Produit A",
    "description": "Description du produit A",
    "categorie": "Catégorie 1",
    "prix": 10.0,
    "quantite_stock": 100,
    "date_creation": "2026-01-02T03:04:05",
}
PRODUIT_B = {
    "id": 2,
    "nom": "Produit B",
    "description": "Description du produit B",
    "categorie": "Catégorie 2",
    "prix": 20.0,
    "quantite_stock": 200,
    "date_creation": "2026-01-02T03:04:05",
}


def inserer_produits(chemin, *produits):
    with closing(sqlite3.connect(chemin)) as base, base:
        for produit in produits:
            date = produit["date_creation"].replace("T", " ") + ".000000"
            base.execute(
                "INSERT INTO product (id, nom, description, categorie, prix,"
                " quantite_stock, date_creation) VALUES (:id, :nom, :description,"
                " :categorie, :prix, :quantite_stock, :date_creation)",
                {**produit, "date_creation": date},
            )


@pytest.fixture(autouse=True)
def base_de_test(tmp_path, monkeypatch):
    """Remplace digimarket.db par une copie qui contient seulement A et B."""
    copie = tmp_path / "digimarket.db"
    shutil.copy(models.CHEMIN_BASE, copie)
    with closing(sqlite3.connect(copie)) as base, base:
        for table in ("order_item", '"order"', "product", "user"):
            base.execute(f"DELETE FROM {table}")
    inserer_produits(copie, PRODUIT_A, PRODUIT_B)
    monkeypatch.setattr(models, "CHEMIN_BASE", copie)
    return copie


@pytest.fixture
def client(base_de_test):
    app = create_app()
    adresse = app.config.get("SQLALCHEMY_DATABASE_URI")
    assert adresse in (None, f"sqlite:///{base_de_test}")
    return app.test_client()


def lire_utilisateur(chemin, email):
    """Lit un utilisateur dans la base de test, sans passer par l'API."""
    with closing(sqlite3.connect(chemin)) as base:
        base.row_factory = sqlite3.Row
        lignes = base.execute("SELECT * FROM user WHERE email = ?", (email,)).fetchall()
    assert len(lignes) == 1, f"{len(lignes)} utilisateur(s) en base pour {email}"
    return dict(lignes[0])


def lire_token(entete):
    """Contenu du token. decode lève une erreur si la signature est fausse."""
    token = entete["Authorization"].removeprefix("Bearer ")
    return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])


@pytest.fixture
def admin(client, base_de_test):
    """Ajoute un admin dans la base, le connecte et renvoie l'en-tête avec son token."""
    compte = {"email": "admin@example.com", "mot_de_passe": "admin-de-test"}
    hache = generate_password_hash(compte["mot_de_passe"], method="pbkdf2:sha256:1")
    with closing(sqlite3.connect(base_de_test)) as base, base:
        base.execute(
            "INSERT INTO user (email, password_hash, nom, role, date_creation)"
            " VALUES (?, ?, 'Admin', 'admin', '2026-01-02 03:04:05.000000')",
            (compte["email"], hache),
        )
    return se_connecter(client, compte)


@pytest.fixture
def utilisateur():
    return {
        "email": f"{uuid4()}@example.com",
        "mot_de_passe": "secret123",
        "nom": "Alice",
    }


@pytest.fixture
def nouveau_produit():
    return {
        "nom": "Produit C",
        "description": "Description du produit C",
        "categorie": "Catégorie 3",
        "prix": 30.0,
        "quantite_stock": 7,
    }


def se_connecter(client, compte):
    """Connecte un utilisateur déjà inscrit et renvoie l'en-tête avec son token."""
    response = client.post(
        "/api/auth/login",
        json={"email": compte["email"], "mot_de_passe": compte["mot_de_passe"]},
    )
    body = response.get_json()
    assert "token" in body, f"login doit renvoyer {{'token': ...}}, pas {body}"
    return {"Authorization": f"Bearer {body['token']}"}


def connecter(client, utilisateur):
    """Inscrit un client, le connecte et renvoie l'en-tête avec son token."""
    client.post("/api/auth/register", json=utilisateur)
    return se_connecter(client, utilisateur)


@pytest.fixture
def alice(client, utilisateur):
    return connecter(client, utilisateur)


@pytest.fixture
def bob(client, utilisateur):
    return connecter(client, {**utilisateur, "email": f"{uuid4()}@example.com"})


@pytest.fixture
def nouvelle_commande():
    return {
        "adresse_livraison": "1 rue de la Paix, 75002 Paris",
        "lignes": [
            {"produit_id": 1, "quantite": 2},
            {"produit_id": 2, "quantite": 3},
        ],
    }


def commander(client, entete, commande):
    """Crée une commande et la renvoie."""
    response = client.post("/api/commandes", json=commande, headers=entete)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def changer_statut(client, admin, commande_id, statut):
    return client.patch(
        f"/api/commandes/{commande_id}", json={"statut": statut}, headers=admin
    )


def sans_id(lignes):
    """Garde seulement le produit et la quantité de chaque ligne."""
    return [
        {"produit_id": ligne["produit_id"], "quantite": ligne["quantite"]}
        for ligne in lignes
    ]


def stocks(client):
    return {p["id"]: p["quantite_stock"] for p in client.get("/api/produits").get_json()}


# --- POST /api/auth/register ---

def test_register_valide(client, utilisateur):
    response = client.post("/api/auth/register", json=utilisateur)
    assert response.status_code == 200, response.get_json()


@pytest.mark.parametrize("champ", ["email", "mot_de_passe", "nom"])
def test_register_champ_manquant(client, utilisateur, champ):
    del utilisateur[champ]
    response = client.post("/api/auth/register", json=utilisateur)
    assert response.status_code == 400, response.get_json()
    assert response.get_json() == {"error": "Missing fields."}


def test_register_enregistre_dans_la_base(client, base_de_test, utilisateur):
    client.post("/api/auth/register", json=utilisateur)
    compte = lire_utilisateur(base_de_test, utilisateur["email"])
    assert compte["nom"] == utilisateur["nom"]
    assert compte["role"] == "client"
    datetime.fromisoformat(compte["date_creation"])


def test_register_hache_le_mot_de_passe(client, base_de_test, utilisateur):
    client.post("/api/auth/register", json=utilisateur)
    hache = lire_utilisateur(base_de_test, utilisateur["email"])["password_hash"]
    assert utilisateur["mot_de_passe"] not in hache, "Mot de passe lisible dans la base"
    assert check_password_hash(hache, utilisateur["mot_de_passe"])


def test_register_email_deja_pris(client, base_de_test, utilisateur):
    client.post("/api/auth/register", json=utilisateur)
    avant = lire_utilisateur(base_de_test, utilisateur["email"])
    autre = {**utilisateur, "nom": "Autre", "mot_de_passe": "autre456"}
    response = client.post("/api/auth/register", json=autre)
    assert response.status_code == 409, response.get_json()
    # Le premier compte ne change pas.
    assert lire_utilisateur(base_de_test, utilisateur["email"]) == avant


def test_register_ne_permet_pas_de_devenir_admin(
    client, base_de_test, utilisateur, nouveau_produit
):
    entete = connecter(client, {**utilisateur, "role": "admin"})
    assert lire_utilisateur(base_de_test, utilisateur["email"])["role"] == "client"
    response = client.post("/api/produits", json=nouveau_produit, headers=entete)
    assert response.status_code in (401, 403), "Un inscrit a obtenu les droits admin"


# --- POST /api/auth/login ---

def test_login_valide(client, utilisateur):
    client.post("/api/auth/register", json=utilisateur)
    response = client.post(
        "/api/auth/login",
        json={"email": utilisateur["email"], "mot_de_passe": utilisateur["mot_de_passe"]},
    )
    assert response.status_code == 200, response.get_json()


@pytest.mark.parametrize("champ", ["email", "mot_de_passe"])
def test_login_champ_manquant(client, utilisateur, champ):
    body = {"email": utilisateur["email"], "mot_de_passe": utilisateur["mot_de_passe"]}
    del body[champ]
    response = client.post("/api/auth/login", json=body)
    assert response.status_code == 400, response.get_json()
    assert response.get_json() == {"error": "Missing fields."}


def test_login_mauvais_mot_de_passe(client, utilisateur):
    client.post("/api/auth/register", json=utilisateur)
    response = client.post(
        "/api/auth/login",
        json={"email": utilisateur["email"], "mot_de_passe": "mauvais"},
    )
    assert response.status_code == 401, response.get_json()


def test_login_avec_deux_utilisateurs(client, utilisateur):
    # Chaque email doit être associé à son propre mot de passe.
    autre = {**utilisateur, "email": f"{uuid4()}@example.com", "mot_de_passe": "autre456"}
    client.post("/api/auth/register", json=utilisateur)
    client.post("/api/auth/register", json=autre)

    for compte in (utilisateur, autre):
        response = client.post(
            "/api/auth/login",
            json={"email": compte["email"], "mot_de_passe": compte["mot_de_passe"]},
        )
        assert response.status_code == 200, response.get_json()

    response = client.post(
        "/api/auth/login",
        json={"email": utilisateur["email"], "mot_de_passe": autre["mot_de_passe"]},
    )
    assert response.status_code == 401, response.get_json()


def test_login_utilisateur_inconnu(client, utilisateur):
    response = client.post(
        "/api/auth/login",
        json={"email": utilisateur["email"], "mot_de_passe": utilisateur["mot_de_passe"]},
    )
    assert response.status_code == 404, response.get_json()


def test_login_apres_redemarrage(client, utilisateur):
    # Une nouvelle application relit la même base : le compte doit y être.
    client.post("/api/auth/register", json=utilisateur)
    se_connecter(create_app().test_client(), utilisateur)


def test_token_du_client(client, base_de_test, alice, utilisateur):
    contenu = lire_token(alice)
    # Le token contient l'id de l'utilisateur, pas son email.
    compte = lire_utilisateur(base_de_test, utilisateur["email"])
    assert contenu["user"] == compte["id"]
    assert contenu["role"] == "client"

    # Le token doit expirer dans une heure environ.
    duree = contenu["exp"] - datetime.now(timezone.utc).timestamp()
    assert 3500 < duree <= 3600


def test_token_de_l_admin(client, admin):
    # Le rôle vient de la base.
    assert lire_token(admin)["role"] == "admin"


# --- POST /auth ---

def test_auth_supprimee(client):
    # L'admin passe maintenant par /api/auth/login.
    response = client.post("/auth", json={"password": "blent"})
    assert response.status_code == 404


# --- GET /api/produits ---

def test_liste_des_produits(client):
    response = client.get("/api/produits")
    assert response.status_code == 200
    assert response.get_json() == [PRODUIT_A, PRODUIT_B]


def test_un_produit(client):
    response = client.get("/api/produits/2")
    assert response.status_code == 200
    assert response.get_json() == PRODUIT_B


# --- Fiche complète ---

@pytest.mark.parametrize("produit_id", ["1", "2"])
def test_fiche_complete(client, produit_id):
    fiche = client.get(f"/api/produits/{produit_id}").get_json()
    assert set(fiche) >= {"id", "date_creation", *CHAMPS_PRODUIT}
    assert isinstance(fiche["quantite_stock"], int)


# --- GET /api/produits?search=... ---

@pytest.fixture
def catalogue(base_de_test):
    # Ajoutés directement dans la base, pour ne pas dépendre de POST.
    clavier = {
        **PRODUIT_A,
        "id": 3,
        "nom": "Clavier",
        "description": "Touches silencieuses",
        "categorie": "Informatique",
    }
    lampe = {
        **PRODUIT_A,
        "id": 4,
        "nom": "Lampe",
        "description": "Lumière douce",
        "categorie": "Maison",
    }
    inserer_produits(base_de_test, clavier, lampe)


@pytest.mark.parametrize(
    "recherche",
    [
        pytest.param("Clavier", id="nom"),
        pytest.param("silencieuses", id="description"),
        pytest.param("Informatique", id="categorie"),
        pytest.param("Clav", id="debut_du_nom"),
        pytest.param("cLAVIER", id="majuscules_ignorees"),
    ],
)
def test_recherche(client, catalogue, recherche):
    response = client.get("/api/produits", query_string={"search": recherche})
    assert response.status_code == 200
    assert [p["id"] for p in response.get_json()] == [3]


def test_recherche_plusieurs_resultats(client, catalogue):
    response = client.get("/api/produits", query_string={"search": "Produit"})
    assert response.status_code == 200
    assert [p["id"] for p in response.get_json()] == [1, 2]


def test_recherche_sans_resultat(client, catalogue):
    response = client.get("/api/produits", query_string={"search": "introuvable"})
    assert response.status_code == 200
    assert response.get_json() == []


# --- POST /api/produits ---

def test_creer_produit(client, admin, nouveau_produit):
    response = client.post("/api/produits", json=nouveau_produit, headers=admin)
    assert response.status_code == 201, response.get_json()
    produit = response.get_json()
    assert isinstance(produit["id"], int)
    # L'API ajoute l'id et la date de création.
    ajoutes = {champ: produit[champ] for champ in ("id", "date_creation")}
    assert produit == {**ajoutes, **nouveau_produit}
    datetime.fromisoformat(produit["date_creation"])
    assert produit in client.get("/api/produits").get_json()


def test_relire_un_produit_cree(client, admin, nouveau_produit):
    # L'id renvoyé à la création doit fonctionner dans /api/produits/<id>.
    cree = client.post("/api/produits", json=nouveau_produit, headers=admin).get_json()
    response = client.get(f"/api/produits/{cree['id']}")
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == cree


def test_produit_garde_apres_redemarrage(client, admin, nouveau_produit):
    # Une nouvelle application relit la même base : le produit doit y être.
    cree = client.post("/api/produits", json=nouveau_produit, headers=admin).get_json()
    response = create_app().test_client().get(f"/api/produits/{cree['id']}")
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == cree


@pytest.mark.parametrize("champ", CHAMPS_PRODUIT)
def test_creer_produit_champ_manquant(client, admin, nouveau_produit, champ):
    del nouveau_produit[champ]
    response = client.post("/api/produits", json=nouveau_produit, headers=admin)
    assert response.status_code == 400, response.get_json()
    assert response.get_json() == {"error": "Missing fields."}


# --- PUT /api/produits/<id> ---

def test_modifier_produit(client, admin, nouveau_produit):
    # L'id et la date de création ne changent pas.
    attendu = {**client.get("/api/produits/1").get_json(), **nouveau_produit}
    response = client.put("/api/produits/1", json=nouveau_produit, headers=admin)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == attendu
    assert client.get("/api/produits/1").get_json() == attendu


@pytest.mark.parametrize("champ", CHAMPS_OBLIGATOIRES_PUT)
def test_modifier_produit_champ_obligatoire_manquant(
    client, admin, nouveau_produit, champ
):
    avant = client.get("/api/produits/1").get_json()
    del nouveau_produit[champ]
    response = client.put("/api/produits/1", json=nouveau_produit, headers=admin)
    assert response.status_code == 400, response.get_json()
    assert response.get_json() == {"error": "Missing fields."}
    # Une requête refusée ne doit rien modifier.
    assert client.get("/api/produits/1").get_json() == avant


def test_modifier_seulement_les_champs_obligatoires(client, admin):
    # description, categorie et quantite_stock ne sont pas envoyés : ils ne changent pas.
    avant = client.get("/api/produits/1").get_json()
    body = {"nom": "Nouveau nom", "prix": 15.0}
    response = client.put("/api/produits/1", json=body, headers=admin)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == {**avant, **body}
    assert client.get("/api/produits/1").get_json() == {**avant, **body}


@pytest.mark.parametrize(
    "champ, valeur",
    [
        ("description", "Nouvelle description"),
        ("categorie", "Nouvelle catégorie"),
        ("quantite_stock", 42),
        ("quantite_stock", 0),
    ],
)
def test_modifier_un_seul_champ_optionnel(client, admin, champ, valeur):
    avant = client.get("/api/produits/1").get_json()
    body = {"nom": avant["nom"], "prix": avant["prix"], champ: valeur}
    response = client.put("/api/produits/1", json=body, headers=admin)
    assert response.status_code == 200, response.get_json()
    assert client.get("/api/produits/1").get_json() == {**avant, champ: valeur}


# --- Valeurs invalides ---

VALEURS_INVALIDES = [
    ("prix", "abc"),
    ("prix", "12"),
    ("prix", -5),
    ("quantite_stock", "abc"),
    ("quantite_stock", -3),
    ("quantite_stock", 2.5),
    ("nom", None),
    ("description", None),
]


@pytest.mark.parametrize("champ, valeur", VALEURS_INVALIDES)
def test_creer_produit_valeur_invalide(client, admin, nouveau_produit, champ, valeur):
    body = {**nouveau_produit, champ: valeur}
    response = client.post("/api/produits", json=body, headers=admin)
    assert response.status_code == 400, response.get_json()
    assert client.get("/api/produits").get_json() == [PRODUIT_A, PRODUIT_B]


@pytest.mark.parametrize("champ, valeur", VALEURS_INVALIDES)
def test_modifier_produit_valeur_invalide(
    client, admin, nouveau_produit, champ, valeur
):
    body = {**nouveau_produit, champ: valeur}
    response = client.put("/api/produits/1", json=body, headers=admin)
    assert response.status_code == 400, response.get_json()
    assert client.get("/api/produits/1").get_json() == PRODUIT_A


# --- Gestion des stocks ---

@pytest.mark.parametrize("stock", [0, 42])
def test_modifier_le_stock(client, admin, stock):
    # Un stock à 0 veut dire « indisponible » : le produit reste au catalogue.
    fiche = client.get("/api/produits/1").get_json()
    autre = client.get("/api/produits/2").get_json()
    attendu = {**fiche, "quantite_stock": stock}
    body = {champ: attendu[champ] for champ in CHAMPS_PRODUIT}

    response = client.put("/api/produits/1", json=body, headers=admin)
    assert response.status_code == 200, response.get_json()
    assert client.get("/api/produits/1").get_json() == attendu
    # Le stock de l'autre produit ne doit pas bouger.
    assert client.get("/api/produits/2").get_json() == autre


def test_creer_produit_sans_stock_disponible(client, admin, nouveau_produit):
    nouveau_produit["quantite_stock"] = 0
    response = client.post("/api/produits", json=nouveau_produit, headers=admin)
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["quantite_stock"] == 0


# --- DELETE /api/produits/<id> ---

def test_supprimer_produit(client, admin):
    response = client.delete("/api/produits/1", headers=admin)
    assert response.status_code == 204
    assert client.get("/api/produits/1").status_code == 404
    assert client.get("/api/produits/2").status_code == 200


# --- Produit inexistant ---

@pytest.mark.parametrize("methode", ["GET", "PUT", "DELETE"])
def test_produit_inexistant(client, admin, nouveau_produit, methode):
    response = client.open(
        "/api/produits/999",
        method=methode,
        json=nouveau_produit,
        headers=admin,
    )
    assert response.status_code == 404, response.get_json()
    assert response.get_json() == {"error": "Produit non trouvé."}


# --- Routes « Admin uniquement » : refusées sans token ---

@pytest.mark.parametrize(
    "methode, url",
    [
        ("POST", "/api/produits"),
        ("PUT", "/api/produits/1"),
        ("DELETE", "/api/produits/1"),
    ],
)
def test_admin_refuse_sans_token(client, nouveau_produit, methode, url):
    avant = client.get("/api/produits").get_json()
    response = client.open(url, method=methode, json=nouveau_produit)
    assert response.status_code in (401, 403), "Route accessible sans token"
    assert client.get("/api/produits").get_json() == avant


# --- Routes « Admin uniquement » : refusées avec un token de client ---

@pytest.mark.parametrize(
    "methode, url",
    [
        ("POST", "/api/produits"),
        ("PUT", "/api/produits/1"),
        ("DELETE", "/api/produits/1"),
    ],
)
def test_admin_refuse_token_client(client, alice, nouveau_produit, methode, url):
    avant = client.get("/api/produits").get_json()
    response = client.open(url, method=methode, json=nouveau_produit, headers=alice)
    assert response.status_code in (401, 403), "Un client a les droits admin"
    assert client.get("/api/produits").get_json() == avant


# --- Commandes : refusées sans token ---

@pytest.mark.parametrize(
    "methode, url, body",
    [
        ("GET", "/api/commandes", None),
        ("GET", "/api/commandes/1", None),
        ("GET", "/api/commandes/1/lignes", None),
        ("POST", "/api/commandes",
         {"adresse_livraison": "Paris", "lignes": [{"produit_id": 1, "quantite": 1}]}),
        ("PATCH", "/api/commandes/1", {"statut": "validée"}),
    ],
)
def test_commandes_refusees_sans_token(client, methode, url, body):
    response = client.open(url, method=methode, json=body)
    assert response.status_code in (401, 403), response.get_json()


# --- POST /api/commandes ---

def test_creer_commande(client, alice, nouvelle_commande):
    commande = commander(client, alice, nouvelle_commande)
    assert isinstance(commande["id"], int)
    # Le client vient du token : il n'est pas envoyé dans la requête.
    assert commande["utilisateur_id"] == lire_token(alice)["user"]
    assert commande["adresse_livraison"] == nouvelle_commande["adresse_livraison"]
    assert sans_id(commande["lignes"]) == nouvelle_commande["lignes"]
    assert commande["statut"] == "en_attente"
    datetime.fromisoformat(commande["date_commande"])


def test_champs_des_lignes(client, alice, nouvelle_commande):
    commande = commander(client, alice, nouvelle_commande)
    lignes = commande["lignes"]
    assert [ligne["commande_id"] for ligne in lignes] == [commande["id"]] * 2
    assert [ligne["prix_unitaire"] for ligne in lignes] == [10.0, 20.0]
    assert len({ligne["id"] for ligne in lignes}) == 2


def test_prix_unitaire_garde_le_prix_de_la_commande(client, admin, alice):
    lignes = [{"produit_id": 1, "quantite": 1}]
    commande = commander(
        client, alice, {"adresse_livraison": "Paris", "lignes": lignes}
    )
    # Le prix du produit change après la commande.
    body = {"nom": "Produit A", "prix": 99.0}
    client.put("/api/produits/1", json=body, headers=admin)
    url = f"/api/commandes/{commande['id']}/lignes"
    assert client.get(url, headers=alice).get_json()[0]["prix_unitaire"] == 10.0


def test_commande_gardee_apres_redemarrage(client, alice, nouvelle_commande):
    commande = commander(client, alice, nouvelle_commande)
    relu = create_app().test_client()
    response = relu.get(f"/api/commandes/{commande['id']}", headers=alice)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == commande


def test_creer_commande_ne_change_pas_le_stock(client, alice, nouvelle_commande):
    avant = stocks(client)
    commander(client, alice, nouvelle_commande)
    assert stocks(client) == avant


@pytest.mark.parametrize("champ", ["adresse_livraison", "lignes"])
def test_creer_commande_champ_manquant(client, alice, nouvelle_commande, champ):
    del nouvelle_commande[champ]
    response = client.post("/api/commandes", json=nouvelle_commande, headers=alice)
    assert response.status_code == 400, response.get_json()


@pytest.mark.parametrize(
    "lignes",
    [
        pytest.param([], id="panier_vide"),
        pytest.param([{"produit_id": 1}], id="sans_quantite"),
        pytest.param([{"quantite": 1}], id="sans_produit"),
        pytest.param([{"produit_id": 1, "quantite": 0}], id="quantite_zero"),
        pytest.param([{"produit_id": 1, "quantite": -1}], id="quantite_negative"),
        pytest.param([{"produit_id": 1, "quantite": "2"}], id="quantite_en_texte"),
        pytest.param([{"produit_id": 1, "quantite": 1.5}], id="quantite_a_virgule"),
    ],
)
def test_creer_commande_lignes_invalides(client, alice, lignes):
    response = client.post(
        "/api/commandes", json={"adresse_livraison": "Paris", "lignes": lignes}, headers=alice
    )
    assert response.status_code == 400, response.get_json()


def test_creer_commande_produit_inexistant(client, alice):
    lignes = [{"produit_id": 999, "quantite": 1}]
    response = client.post(
        "/api/commandes", json={"adresse_livraison": "Paris", "lignes": lignes}, headers=alice
    )
    assert response.status_code == 404, response.get_json()


def test_creer_commande_stock_insuffisant(client, alice, admin):
    lignes = [{"produit_id": 1, "quantite": stocks(client)[1] + 1}]
    response = client.post(
        "/api/commandes", json={"adresse_livraison": "Paris", "lignes": lignes}, headers=alice
    )
    assert response.status_code == 409, response.get_json()
    # La commande refusée ne doit pas être enregistrée.
    assert client.get("/api/commandes", headers=admin).get_json() == []


def test_commander_tout_le_stock(client, alice):
    lignes = [{"produit_id": 1, "quantite": stocks(client)[1]}]
    commander(client, alice, {"adresse_livraison": "Paris", "lignes": lignes})


# --- GET /api/commandes ---

def test_client_voit_seulement_ses_commandes(client, alice, bob, nouvelle_commande):
    commande_alice = commander(client, alice, nouvelle_commande)
    commande_bob = commander(client, bob, nouvelle_commande)
    for entete, commande in ((alice, commande_alice), (bob, commande_bob)):
        response = client.get("/api/commandes", headers=entete)
        assert response.status_code == 200, response.get_json()
        assert response.get_json() == [commande]


def test_admin_voit_toutes_les_commandes(
    client, admin, alice, bob, nouvelle_commande
):
    attendues = [
        commander(client, alice, nouvelle_commande),
        commander(client, bob, nouvelle_commande),
    ]
    response = client.get("/api/commandes", headers=admin)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == attendues


def test_liste_des_commandes_vide(client, alice):
    response = client.get("/api/commandes", headers=alice)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == []


# --- GET /api/commandes/<id> et /api/commandes/<id>/lignes ---

@pytest.mark.parametrize("role", ["alice", "admin"])
def test_une_commande(client, alice, admin, nouvelle_commande, role):
    commande = commander(client, alice, nouvelle_commande)
    entete = {"alice": alice, "admin": admin}[role]
    response = client.get(f"/api/commandes/{commande['id']}", headers=entete)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == commande


@pytest.mark.parametrize("role", ["alice", "admin"])
def test_lignes_d_une_commande(client, alice, admin, nouvelle_commande, role):
    commande = commander(client, alice, nouvelle_commande)
    entete = {"alice": alice, "admin": admin}[role]
    response = client.get(f"/api/commandes/{commande['id']}/lignes", headers=entete)
    assert response.status_code == 200, response.get_json()
    assert sans_id(response.get_json()) == nouvelle_commande["lignes"]


@pytest.mark.parametrize("fin_url", ["", "/lignes"])
def test_commande_d_un_autre_client(client, alice, bob, nouvelle_commande, fin_url):
    commande = commander(client, alice, nouvelle_commande)
    response = client.get(f"/api/commandes/{commande['id']}{fin_url}", headers=bob)
    assert response.status_code in (403, 404), "Bob voit la commande d'Alice"


@pytest.mark.parametrize("fin_url", ["", "/lignes"])
def test_commande_inexistante(client, alice, fin_url):
    response = client.get(f"/api/commandes/999{fin_url}", headers=alice)
    assert response.status_code == 404, response.get_json()


# --- PATCH /api/commandes/<id> ---

@pytest.mark.parametrize("statut", ["validée", "annulée"])
def test_changer_le_statut(client, admin, alice, nouvelle_commande, statut):
    commande = commander(client, alice, nouvelle_commande)
    response = changer_statut(client, admin, commande["id"], statut)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == {**commande, "statut": statut}
    # Le client voit le nouveau statut.
    relue = client.get(f"/api/commandes/{commande['id']}", headers=alice)
    assert relue.get_json()["statut"] == statut


def test_statut_refuse_au_client(client, alice, nouvelle_commande):
    commande = commander(client, alice, nouvelle_commande)
    response = changer_statut(client, alice, commande["id"], "validée")
    assert response.status_code in (401, 403), "Un client change le statut"
    relue = client.get(f"/api/commandes/{commande['id']}", headers=alice)
    assert relue.get_json()["statut"] == "en_attente"


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"statut": "perdue"}, id="statut_inconnu"),
        pytest.param({"statut": "livree"}, id="statut_hors_consigne"),
        pytest.param({}, id="statut_manquant"),
    ],
)
def test_statut_invalide(client, admin, alice, nouvelle_commande, body):
    commande = commander(client, alice, nouvelle_commande)
    url = f"/api/commandes/{commande['id']}"
    response = client.patch(url, json=body, headers=admin)
    assert response.status_code == 400, response.get_json()
    assert client.get(url, headers=admin).get_json() == commande


def test_statut_commande_inexistante(client, admin):
    response = changer_statut(client, admin, "999", "validée")
    assert response.status_code == 404, response.get_json()


# --- Commandes et stock ---

def test_valider_baisse_le_stock_une_seule_fois(
    client, admin, alice, nouvelle_commande
):
    avant = stocks(client)
    commande = commander(client, alice, nouvelle_commande)
    attendu = {**avant, 1: avant[1] - 2, 2: avant[2] - 3}

    changer_statut(client, admin, commande["id"], "validée")
    assert stocks(client) == attendu
    # Ni une deuxième validation, ni l'expédition ne doivent le baisser encore.
    changer_statut(client, admin, commande["id"], "validée")
    assert stocks(client) == attendu
    response = changer_statut(client, admin, commande["id"], "expédiée")
    assert response.status_code == 200, response.get_json()
    assert stocks(client) == attendu


def test_valider_avec_deux_lignes_du_meme_produit(client, admin, alice):
    avant = stocks(client)
    lignes = [{"produit_id": 1, "quantite": 2}, {"produit_id": 1, "quantite": 3}]
    commande = commander(client, alice, {"adresse_livraison": "Paris", "lignes": lignes})
    changer_statut(client, admin, commande["id"], "validée")
    assert stocks(client) == {**avant, 1: avant[1] - 5}


def test_annuler_une_commande_en_attente_garde_le_stock(
    client, admin, alice, nouvelle_commande
):
    avant = stocks(client)
    commande = commander(client, alice, nouvelle_commande)
    response = changer_statut(client, admin, commande["id"], "annulée")
    assert response.status_code == 200, response.get_json()
    assert stocks(client) == avant


@pytest.mark.parametrize(
    "inverser",
    [
        pytest.param(False, id="manque_sur_la_derniere_ligne"),
        pytest.param(True, id="manque_sur_la_premiere_ligne"),
    ],
)
def test_valider_sans_stock_suffisant(client, admin, alice, bob, inverser):
    # Alice et Bob commandent tout le stock du produit 2 : un seul peut l'avoir.
    # Le stock de chaque ligne doit être vérifié, quel que soit leur ordre.
    tout = {"produit_id": 2, "quantite": stocks(client)[2]}
    commande_alice = commander(client, alice, {"adresse_livraison": "Paris", "lignes": [tout]})
    lignes_bob = [{"produit_id": 1, "quantite": 1}, tout]
    if inverser:
        lignes_bob.reverse()
    commande_bob = commander(
        client, bob, {"adresse_livraison": "Lyon", "lignes": lignes_bob}
    )
    response = changer_statut(client, admin, commande_alice["id"], "validée")
    assert response.status_code == 200, response.get_json()
    apres_alice = stocks(client)

    response = changer_statut(client, admin, commande_bob["id"], "validée")
    assert response.status_code == 409, response.get_json()
    # Rien ne change : ni le stock (même celui du produit 1), ni le statut.
    assert stocks(client) == apres_alice
    relue = client.get(f"/api/commandes/{commande_bob['id']}", headers=bob)
    assert relue.get_json()["statut"] == "en_attente"


def test_valider_deux_lignes_qui_depassent_le_stock(client, admin, alice):
    avant = stocks(client)
    lignes = [{"produit_id": 1, "quantite": 60}, {"produit_id": 1, "quantite": 60}]
    commande = commander(client, alice, {"adresse_livraison": "Paris", "lignes": lignes})
    response = changer_statut(client, admin, commande["id"], "validée")
    assert response.status_code == 409, response.get_json()
    assert stocks(client) == avant
    relue = client.get(f"/api/commandes/{commande['id']}", headers=alice)
    assert relue.get_json()["statut"] == "en_attente"


def test_annuler_une_commande_validee_rend_le_stock(
    client, admin, alice, nouvelle_commande
):
    avant = stocks(client)
    commande = commander(client, alice, nouvelle_commande)
    changer_statut(client, admin, commande["id"], "validée")
    assert stocks(client) != avant
    response = changer_statut(client, admin, commande["id"], "annulée")
    assert response.status_code == 200, response.get_json()
    assert stocks(client) == avant


@pytest.mark.parametrize(
    "etapes, refuse",
    [
        pytest.param([], "expédiée", id="expedier_sans_valider"),
        pytest.param(["validée"], "validée", id="valider_deux_fois"),
        pytest.param(["validée"], "en_attente", id="revenir_en_attente"),
        pytest.param(["validée", "expédiée"], "annulée", id="annuler_apres_expedition"),
        pytest.param(["annulée"], "validée", id="valider_apres_annulation"),
    ],
)
def test_changement_de_statut_refuse(
    client, admin, alice, nouvelle_commande, etapes, refuse
):
    commande = commander(client, alice, nouvelle_commande)
    for statut in etapes:
        response = changer_statut(client, admin, commande["id"], statut)
        assert response.status_code == 200, response.get_json()
    avant = stocks(client)
    response = changer_statut(client, admin, commande["id"], refuse)
    assert response.status_code == 409, response.get_json()
    assert stocks(client) == avant
    relue = client.get(f"/api/commandes/{commande['id']}", headers=alice)
    assert relue.get_json()["statut"] == (["en_attente"] + etapes)[-1]


# --- Route inconnue ---

def test_route_inconnue(client):
    response = client.get("/inconnue")
    assert response.status_code == 404
    assert response.get_json() == {"error": "Ressource introuvable"}

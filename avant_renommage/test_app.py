from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

import jwt
import pytest

from app import JWT_SECRET, Produit, bdd, commandes, create_app, produits

CHAMPS_PRODUIT = ["name", "description", "category", "price", "stock"]
# Pour PUT, seuls ces champs sont obligatoires. Les autres sont optionnels.
CHAMPS_OBLIGATOIRES_PUT = ["name", "price"]


@pytest.fixture(autouse=True)
def donnees_intactes():
    # Remet les données comme au départ après chaque test.
    bdd_depart, produits_depart = deepcopy(bdd), deepcopy(produits)
    commandes_depart = deepcopy(commandes)
    # Les id sont tirés au hasard : on les fixe pour pouvoir écrire /api/produits/1.
    produits[0].id, produits[1].id = "1", "2"
    yield
    bdd.clear()
    bdd.update(bdd_depart)
    produits[:] = produits_depart
    commandes[:] = commandes_depart


@pytest.fixture
def client():
    return create_app().test_client()


@pytest.fixture
def admin(client):
    # En-tête envoyé avec le token, pour les routes réservées à l'admin.
    token = client.post("/auth", json={"password": "blent"}).get_json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def utilisateur():
    # Un mail différent à chaque test, pour qu'ils restent indépendants.
    return {
        "mail": f"{uuid4()}@example.com",
        "password": "secret123",
        "name": "Alice",
        "age": 30,
        "city": "Paris",
    }


@pytest.fixture
def nouveau_produit():
    return {
        "name": "Produit C",
        "description": "Description du produit C",
        "category": "Catégorie 3",
        "price": 30.0,
        "stock": 7,
    }


def connecter(client, utilisateur):
    """Inscrit un client, le connecte et renvoie l'en-tête avec son token."""
    client.post("/api/auth/register", json=utilisateur)
    response = client.post(
        "/api/auth/login",
        json={"mail": utilisateur["mail"], "password": utilisateur["password"]},
    )
    body = response.get_json()
    assert "token" in body, "login doit renvoyer {'token': ...}"
    return {"Authorization": f"Bearer {body['token']}"}


@pytest.fixture
def alice(client, utilisateur):
    return connecter(client, utilisateur)


@pytest.fixture
def bob(client, utilisateur):
    return connecter(client, {**utilisateur, "mail": f"{uuid4()}@example.com"})


@pytest.fixture
def nouvelle_commande():
    return {
        "address": "1 rue de la Paix, 75002 Paris",
        "lignes": [
            {"product_id": "1", "quantity": 2},
            {"product_id": "2", "quantity": 3},
        ],
    }


def commander(client, entete, commande):
    """Crée une commande et la renvoie."""
    response = client.post("/api/commandes", json=commande, headers=entete)
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def changer_statut(client, admin, commande_id, statut):
    return client.patch(
        f"/api/commandes/{commande_id}", json={"status": statut}, headers=admin
    )


def sans_id(lignes):
    """Garde seulement le produit et la quantité de chaque ligne."""
    return [
        {"product_id": ligne["product_id"], "quantity": ligne["quantity"]}
        for ligne in lignes
    ]


def stocks(client):
    return {p["id"]: p["stock"] for p in client.get("/api/produits").get_json()}


# --- POST /api/auth/register ---

def test_register_valide(client, utilisateur):
    response = client.post("/api/auth/register", json=utilisateur)
    assert response.status_code == 200, response.get_json()


@pytest.mark.parametrize("champ", ["mail", "password", "name", "age", "city"])
def test_register_champ_manquant(client, utilisateur, champ):
    del utilisateur[champ]
    response = client.post("/api/auth/register", json=utilisateur)
    assert response.status_code == 400, response.get_json()
    assert response.get_json() == {"error": "Missing fields."}


# --- POST /api/auth/login ---

def test_login_valide(client, utilisateur):
    client.post("/api/auth/register", json=utilisateur)
    response = client.post(
        "/api/auth/login",
        json={"mail": utilisateur["mail"], "password": utilisateur["password"]},
    )
    assert response.status_code == 200, response.get_json()


@pytest.mark.parametrize("champ", ["mail", "password"])
def test_login_champ_manquant(client, utilisateur, champ):
    body = {"mail": utilisateur["mail"], "password": utilisateur["password"]}
    del body[champ]
    response = client.post("/api/auth/login", json=body)
    assert response.status_code == 400, response.get_json()
    assert response.get_json() == {"error": "Missing fields."}


def test_login_mauvais_mot_de_passe(client, utilisateur):
    client.post("/api/auth/register", json=utilisateur)
    response = client.post(
        "/api/auth/login",
        json={"mail": utilisateur["mail"], "password": "mauvais"},
    )
    assert response.status_code == 401, response.get_json()


def test_login_avec_deux_utilisateurs(client, utilisateur):
    # Chaque mail doit être associé à son propre mot de passe.
    autre = {**utilisateur, "mail": f"{uuid4()}@example.com", "password": "autre456"}
    client.post("/api/auth/register", json=utilisateur)
    client.post("/api/auth/register", json=autre)

    for compte in (utilisateur, autre):
        response = client.post(
            "/api/auth/login",
            json={"mail": compte["mail"], "password": compte["password"]},
        )
        assert response.status_code == 200, response.get_json()

    response = client.post(
        "/api/auth/login",
        json={"mail": utilisateur["mail"], "password": autre["password"]},
    )
    assert response.status_code == 401, response.get_json()


def test_login_utilisateur_inconnu(client, utilisateur):
    response = client.post(
        "/api/auth/login",
        json={"mail": utilisateur["mail"], "password": utilisateur["password"]},
    )
    assert response.status_code == 404, response.get_json()


def test_login_renvoie_un_token_valide(client, alice):
    token = alice["Authorization"].removeprefix("Bearer ")
    # decode lève une erreur si la signature est fausse ou le token expiré.
    contenu = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    assert "exp" in contenu, "Le token doit avoir une date d'expiration"


# --- POST /auth ---

def test_auth_renvoie_un_token_valide(client):
    response = client.post("/auth", json={"password": "blent"})
    assert response.status_code == 200, response.get_json()

    # decode vérifie aussi la signature et la date d'expiration.
    contenu = jwt.decode(
        response.get_json()["token"], JWT_SECRET, algorithms=["HS256"]
    )
    assert contenu["user"] == "blentie"

    # Le token doit expirer dans une heure environ.
    duree = contenu["exp"] - datetime.now(timezone.utc).timestamp()
    assert 3500 < duree <= 3600


@pytest.mark.parametrize("body", [{"password": "mauvais"}, {}])
def test_auth_refusee(client, body):
    response = client.post("/auth", json=body)
    assert response.status_code == 401
    assert response.get_json() == {"error": "Mot de passe invalide."}


# --- GET /api/produits ---

def test_liste_des_produits(client):
    response = client.get("/api/produits")
    assert response.status_code == 200
    assert response.get_json() == [produit.to_dict() for produit in produits]
    assert len(response.get_json()) == 2


def test_un_produit(client):
    response = client.get("/api/produits/2")
    assert response.status_code == 200
    assert response.get_json() == produits[1].to_dict()


# --- Fiche complète ---

@pytest.mark.parametrize("produit_id", ["1", "2"])
def test_fiche_complete(client, produit_id):
    fiche = client.get(f"/api/produits/{produit_id}").get_json()
    assert set(fiche) >= {"id", *CHAMPS_PRODUIT}
    assert isinstance(fiche["stock"], int)


# --- GET /api/produits?search=... ---

@pytest.fixture
def catalogue():
    # Ajoutés directement dans la liste, pour ne pas dépendre de POST.
    clavier = Produit("Clavier", 50.0, "Touches silencieuses", "Informatique", 5)
    lampe = Produit("Lampe", 25.0, "Lumière douce", "Maison", 0)
    clavier.id, lampe.id = "clavier", "lampe"
    produits.extend([clavier, lampe])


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
    assert [p["id"] for p in response.get_json()] == ["clavier"]


def test_recherche_plusieurs_resultats(client, catalogue):
    response = client.get("/api/produits", query_string={"search": "Produit"})
    assert response.status_code == 200
    assert [p["id"] for p in response.get_json()] == ["1", "2"]


def test_recherche_sans_resultat(client, catalogue):
    response = client.get("/api/produits", query_string={"search": "introuvable"})
    assert response.status_code == 200
    assert response.get_json() == []


# --- POST /api/produits ---

def test_creer_produit(client, admin, nouveau_produit):
    response = client.post("/api/produits", json=nouveau_produit, headers=admin)
    assert response.status_code == 201, response.get_json()
    produit = response.get_json()
    assert isinstance(produit["id"], str)
    assert produit == {"id": produit["id"], **nouveau_produit}
    assert produit in client.get("/api/produits").get_json()


def test_relire_un_produit_cree(client, admin, nouveau_produit):
    # L'id renvoyé à la création doit fonctionner dans /api/produits/<id>.
    cree = client.post("/api/produits", json=nouveau_produit, headers=admin).get_json()
    response = client.get(f"/api/produits/{cree['id']}")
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
    attendu = {"id": "1", **nouveau_produit}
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
    # description, category et stock ne sont pas envoyés : ils ne changent pas.
    avant = client.get("/api/produits/1").get_json()
    body = {"name": "Nouveau nom", "price": 15.0}
    response = client.put("/api/produits/1", json=body, headers=admin)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == {**avant, **body}
    assert client.get("/api/produits/1").get_json() == {**avant, **body}


@pytest.mark.parametrize(
    "champ, valeur",
    [
        ("description", "Nouvelle description"),
        ("category", "Nouvelle catégorie"),
        ("stock", 42),
        ("stock", 0),
    ],
)
def test_modifier_un_seul_champ_optionnel(client, admin, champ, valeur):
    avant = client.get("/api/produits/1").get_json()
    body = {"name": avant["name"], "price": avant["price"], champ: valeur}
    response = client.put("/api/produits/1", json=body, headers=admin)
    assert response.status_code == 200, response.get_json()
    assert client.get("/api/produits/1").get_json() == {**avant, champ: valeur}


# --- Gestion des stocks ---

@pytest.mark.parametrize("stock", [0, 42])
def test_modifier_le_stock(client, admin, stock):
    # Un stock à 0 veut dire « indisponible » : le produit reste au catalogue.
    fiche = client.get("/api/produits/1").get_json()
    autre = client.get("/api/produits/2").get_json()
    attendu = {**fiche, "stock": stock}
    body = {champ: valeur for champ, valeur in attendu.items() if champ != "id"}

    response = client.put("/api/produits/1", json=body, headers=admin)
    assert response.status_code == 200, response.get_json()
    assert client.get("/api/produits/1").get_json() == attendu
    # Le stock de l'autre produit ne doit pas bouger.
    assert client.get("/api/produits/2").get_json() == autre


def test_creer_produit_sans_stock_disponible(client, admin, nouveau_produit):
    nouveau_produit["stock"] = 0
    response = client.post("/api/produits", json=nouveau_produit, headers=admin)
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["stock"] == 0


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
         {"address": "Paris", "lignes": [{"product_id": "1", "quantity": 1}]}),
        ("PATCH", "/api/commandes/1", {"status": "validee"}),
    ],
)
def test_commandes_refusees_sans_token(client, methode, url, body):
    response = client.open(url, method=methode, json=body)
    assert response.status_code in (401, 403), response.get_json()


# --- POST /api/commandes ---

def test_creer_commande(client, alice, utilisateur, nouvelle_commande):
    commande = commander(client, alice, nouvelle_commande)
    assert isinstance(commande["id"], str)
    # Le client vient du token : il n'est pas envoyé dans la requête.
    assert commande["user_id"] == utilisateur["mail"]
    assert commande["address"] == nouvelle_commande["address"]
    assert sans_id(commande["lignes"]) == nouvelle_commande["lignes"]
    assert commande["status"] == "en_attente"


@pytest.mark.parametrize(
    "lignes, total",
    [
        # Produit A (id 1) à 10, Produit B (id 2) à 20
        pytest.param(
            [{"product_id": "1", "quantity": 2}, {"product_id": "2", "quantity": 3}],
            80.0,
            id="deux_produits",
        ),
        pytest.param([{"product_id": "2", "quantity": 3}], 60.0, id="produit_2_seul"),
    ],
)
def test_prix_total_calcule_par_l_api(client, alice, lignes, total):
    commande = commander(client, alice, {"address": "Paris", "lignes": lignes})
    assert commande["total_price"] == pytest.approx(total)


def test_creer_commande_ne_change_pas_le_stock(client, alice, nouvelle_commande):
    avant = stocks(client)
    commander(client, alice, nouvelle_commande)
    assert stocks(client) == avant


@pytest.mark.parametrize("champ", ["address", "lignes"])
def test_creer_commande_champ_manquant(client, alice, nouvelle_commande, champ):
    del nouvelle_commande[champ]
    response = client.post("/api/commandes", json=nouvelle_commande, headers=alice)
    assert response.status_code == 400, response.get_json()


@pytest.mark.parametrize(
    "lignes",
    [
        pytest.param([], id="panier_vide"),
        pytest.param([{"product_id": "1"}], id="sans_quantite"),
        pytest.param([{"quantity": 1}], id="sans_produit"),
        pytest.param([{"product_id": "1", "quantity": 0}], id="quantite_zero"),
        pytest.param([{"product_id": "1", "quantity": -1}], id="quantite_negative"),
    ],
)
def test_creer_commande_lignes_invalides(client, alice, lignes):
    response = client.post(
        "/api/commandes", json={"address": "Paris", "lignes": lignes}, headers=alice
    )
    assert response.status_code == 400, response.get_json()


def test_creer_commande_produit_inexistant(client, alice):
    lignes = [{"product_id": "999", "quantity": 1}]
    response = client.post(
        "/api/commandes", json={"address": "Paris", "lignes": lignes}, headers=alice
    )
    assert response.status_code == 404, response.get_json()


def test_creer_commande_stock_insuffisant(client, alice, admin):
    lignes = [{"product_id": "1", "quantity": stocks(client)["1"] + 1}]
    response = client.post(
        "/api/commandes", json={"address": "Paris", "lignes": lignes}, headers=alice
    )
    assert response.status_code == 409, response.get_json()
    # La commande refusée ne doit pas être enregistrée.
    assert client.get("/api/commandes", headers=admin).get_json() == []


def test_commander_tout_le_stock(client, alice):
    lignes = [{"product_id": "1", "quantity": stocks(client)["1"]}]
    commander(client, alice, {"address": "Paris", "lignes": lignes})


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

@pytest.mark.parametrize("statut", ["validee", "annulee"])
def test_changer_le_statut(client, admin, alice, nouvelle_commande, statut):
    commande = commander(client, alice, nouvelle_commande)
    response = changer_statut(client, admin, commande["id"], statut)
    assert response.status_code == 200, response.get_json()
    assert response.get_json() == {**commande, "status": statut}
    # Le client voit le nouveau statut.
    relue = client.get(f"/api/commandes/{commande['id']}", headers=alice)
    assert relue.get_json()["status"] == statut


def test_statut_refuse_au_client(client, alice, nouvelle_commande):
    commande = commander(client, alice, nouvelle_commande)
    response = changer_statut(client, alice, commande["id"], "validee")
    assert response.status_code in (401, 403), "Un client change le statut"
    relue = client.get(f"/api/commandes/{commande['id']}", headers=alice)
    assert relue.get_json()["status"] == "en_attente"


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"status": "perdue"}, id="statut_inconnu"),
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
    response = changer_statut(client, admin, "999", "validee")
    assert response.status_code == 404, response.get_json()


# --- Commandes et stock ---

def test_valider_baisse_le_stock_une_seule_fois(
    client, admin, alice, nouvelle_commande
):
    avant = stocks(client)
    commande = commander(client, alice, nouvelle_commande)
    attendu = {**avant, "1": avant["1"] - 2, "2": avant["2"] - 3}

    changer_statut(client, admin, commande["id"], "validee")
    assert stocks(client) == attendu
    # Ni une deuxième validation, ni l'expédition ne doivent le baisser encore.
    changer_statut(client, admin, commande["id"], "validee")
    assert stocks(client) == attendu
    response = changer_statut(client, admin, commande["id"], "expediee")
    assert response.status_code == 200, response.get_json()
    assert stocks(client) == attendu


def test_valider_avec_deux_lignes_du_meme_produit(client, admin, alice):
    avant = stocks(client)
    lignes = [{"product_id": "1", "quantity": 2}, {"product_id": "1", "quantity": 3}]
    commande = commander(client, alice, {"address": "Paris", "lignes": lignes})
    changer_statut(client, admin, commande["id"], "validee")
    assert stocks(client) == {**avant, "1": avant["1"] - 5}


def test_annuler_une_commande_en_attente_garde_le_stock(
    client, admin, alice, nouvelle_commande
):
    avant = stocks(client)
    commande = commander(client, alice, nouvelle_commande)
    response = changer_statut(client, admin, commande["id"], "annulee")
    assert response.status_code == 200, response.get_json()
    assert stocks(client) == avant


def test_valider_sans_stock_suffisant(client, admin, alice, bob):
    # Alice et Bob commandent tout le stock du produit 2 : un seul peut l'avoir.
    tout = {"product_id": "2", "quantity": stocks(client)["2"]}
    commande_alice = commander(client, alice, {"address": "Paris", "lignes": [tout]})
    commande_bob = commander(
        client,
        bob,
        {"address": "Lyon", "lignes": [{"product_id": "1", "quantity": 1}, tout]},
    )
    response = changer_statut(client, admin, commande_alice["id"], "validee")
    assert response.status_code == 200, response.get_json()
    apres_alice = stocks(client)

    response = changer_statut(client, admin, commande_bob["id"], "validee")
    assert response.status_code == 409, response.get_json()
    # Rien ne change : ni le stock (même celui du produit 1), ni le statut.
    assert stocks(client) == apres_alice
    relue = client.get(f"/api/commandes/{commande_bob['id']}", headers=bob)
    assert relue.get_json()["status"] == "en_attente"


# --- Route inconnue ---

def test_route_inconnue(client):
    response = client.get("/inconnue")
    assert response.status_code == 404
    assert response.get_json() == {"error": "Ressource introuvable"}

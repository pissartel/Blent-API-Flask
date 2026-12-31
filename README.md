# API e-commerce DigiMarket

API REST écrite avec Flask pour gérer les produits, les utilisateurs et les commandes d'une boutique en ligne. Les données sont dans une base SQLite, `digimarket.db`.

## Installation (Mac)

Il faut Python 3.11 ou plus récent. Vérifie avec `python3 --version`.

Depuis le dossier du projet :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Dans un nouveau terminal, relance `source .venv/bin/activate` avant les commandes qui suivent.

### Clé secrète

Les tokens sont signés avec une clé lue dans un fichier `.env`, qui ne doit pas être partagé. Pour le créer avec une clé aléatoire :

```bash
python -c "import secrets; print('JWT_SECRET=' + secrets.token_hex(32))" > .env
```

`.env.example` montre le format attendu. Sans ce fichier, l'API s'arrête avec `KeyError: 'JWT_SECRET'`.

### Premier admin

L'inscription crée toujours un client. Pour créer un admin :

```bash
python creer_admin.py
```

Le script demande un email, un nom et un mot de passe. Le mot de passe ne s'affiche pas pendant la saisie.

### Produits de démonstration (facultatif)

```bash
python ajouter_produits.py
```

## Lancer l'API

Appuie sur `F5` dans VS Code, ou lance :

```bash
flask --app app run --debug --port 5001
```

L'API répond sur http://127.0.0.1:5001. Pour vérifier, ouvre http://127.0.0.1:5001/api/produits.

Le port 5001 est choisi car le port 5000 est souvent occupé par AirPlay sur Mac.

## Lancer les tests

```bash
pytest
```

Les tests utilisent une copie de la base : `digimarket.db` n'est jamais modifiée.

## Routes

| Méthode | Route | Accès | Rôle |
| --- | --- | --- | --- |
| POST | `/api/auth/register` | public | Créer un compte client |
| POST | `/api/auth/login` | public | Se connecter et recevoir un token |
| GET | `/api/produits` | public | Lister les produits, ou les chercher avec `?search=` |
| GET | `/api/produits/<id>` | public | Voir un produit |
| POST | `/api/produits` | admin | Créer un produit |
| PUT | `/api/produits/<id>` | admin | Modifier un produit |
| DELETE | `/api/produits/<id>` | admin | Supprimer un produit |
| GET | `/api/commandes` | connecté | Lister ses commandes, ou toutes pour un admin |
| GET | `/api/commandes/<id>` | connecté | Voir une commande |
| GET | `/api/commandes/<id>/lignes` | connecté | Voir les lignes d'une commande |
| POST | `/api/commandes` | connecté | Créer une commande |
| PATCH | `/api/commandes/<id>` | admin | Changer le statut d'une commande |

Un client ne voit que ses propres commandes.

### Corps des requêtes

| Requête | Champs JSON |
| --- | --- |
| Inscription | `email`, `mot_de_passe`, `nom` |
| Connexion | `email`, `mot_de_passe` |
| Créer un produit | `nom`, `description`, `categorie`, `prix`, `quantite_stock` |
| Modifier un produit | `nom` et `prix` obligatoires, les autres champs sont facultatifs |
| Créer une commande | `adresse_livraison`, `lignes` (liste de `produit_id` et `quantite`) |
| Changer un statut | `statut` |

### Exemple

Créer un compte, se connecter, puis commander :

```bash
curl -X POST http://127.0.0.1:5001/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "mot_de_passe": "secret123", "nom": "Alice"}'

curl -X POST http://127.0.0.1:5001/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "alice@example.com", "mot_de_passe": "secret123"}'
```

La connexion renvoie `{"token": "..."}`. Ce token est valable une heure et s'envoie dans l'en-tête `Authorization` :

```bash
curl -X POST http://127.0.0.1:5001/api/commandes \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer COLLE_LE_TOKEN_ICI" \
  -d '{"adresse_livraison": "1 rue de la Paix, Paris", "lignes": [{"produit_id": 1, "quantite": 2}]}'
```

## Commandes et stock

- Une commande commence en `en_attente`. Le stock est vérifié, mais il ne baisse pas encore.
- `en_attente` peut devenir `validée` (le stock baisse) ou `annulée`.
- `validée` peut devenir `expédiée` ou `annulée` (le stock est rendu).
- `expédiée` et `annulée` ne changent plus.
- Chaque ligne garde le prix du produit au moment de la commande.

## Codes d'erreur

Les erreurs sont renvoyées sous la forme `{"error": "..."}`.

| Code | Signification |
| --- | --- |
| 400 | Champ manquant ou valeur invalide |
| 401 | Token absent ou invalide, droits insuffisants, ou mauvais mot de passe |
| 404 | Élément introuvable |
| 409 | Email déjà utilisé, stock insuffisant ou changement de statut impossible |

## Fichiers

- `app.py` : les routes de l'API
- `models.py` : les tables de la base et la connexion
- `digimarket.db` : la base de données
- `creer_admin.py` : crée un admin
- `ajouter_produits.py` : ajoute des produits de démonstration
- `tests/` : les tests
- `requirements.txt` : les paquets à installer
- `.env.example` : modèle du fichier `.env`

## Utilisation de Claude Code

Ce README et les tests ont été faits avec Claude Code. Claude a aussi généré les squelettes de certaines fonctions de l'API et des modèles. Le reste du code de l'API a été écrit par l'élève.

Pendant le développement, Claude a aidé à trouver et corriger des bugs. Il a aussi créé les scripts `creer_admin.py` et `ajouter_produits.py`.

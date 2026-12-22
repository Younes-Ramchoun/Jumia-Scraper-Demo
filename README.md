# Jumia Data Studio

Projet indépendant de démonstration pour découvrir le scraping et un pipeline
ETL avec Jumia Maroc.
L’application collecte des produits, les enregistre dans SQLite et permet de
les consulter et de les exporter.

## Fonctionnalités

- Synchroniser les catégories principales visibles sur Jumia.
- Collecter par mot-clé, catégorie, ou combinaison des deux.
- Consulter, rechercher, filtrer par catégorie et supprimer les produits.
- Voir les statistiques calculées à partir des données collectées.
- Exporter les résultats en CSV ou Excel.

Les catégories proviennent du menu Jumia et peuvent être actualisées dans
l’interface. Les anciennes collectes gardent leur mot-clé ; leur catégorie
n’est pas déduite automatiquement.

## Démarrer avec Docker

Depuis la racine du dépôt :

```powershell
docker compose up --build
```

Ouvrir ensuite <http://127.0.0.1:8000>.

Les données sont conservées dans le volume Docker `jumia-data`. Une nouvelle
installation démarre sans données d’exemple. `docker compose down` arrête
l’application sans supprimer les données persistées.

## Tests

Après le démarrage du conteneur :

```powershell
docker compose exec jumia-dashboard python -m pytest -q
```

## Structure du projet

- `app\` : API, base SQLite, gestion des collectes et interface web.
- `Jumia_ETL\jumia_scraper.py` : extraction des produits Jumia.
- `tests\` : tests de l’API, de la base et du scraper.
- `Dockerfile` et `docker-compose.yml` : construction et exécution.

## Pour aller plus loin

Quelques extensions possibles pour les projets étudiants :

- Ajouter des filtres par marque ou catégorie.
- Extraire les notes et avis des produits.
- Ajouter un historique d’évolution des prix.
- Comparer les prix de plusieurs sources.
- Ajouter une planification des collectes.

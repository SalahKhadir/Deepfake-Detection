# MédiaTrace | Socle du rapport technique

**Détection automatique des deepfakes dans les images et les vidéos**

EMSI Rabat, module Deep Learning · Salah KHADIR et Soumia RACHIDI

## Introduction et problématique

Un média manipulé peut conserver suffisamment de détails plausibles pour rendre une inspection visuelle incertaine. MédiaTrace étudie la classification automatique de ce type de contenu à partir d’images fixes et d’images extraites de vidéos courtes. L’objectif est de fournir un signal d’aide à l’examen et de rendre explicite le traitement qui produit ce signal.

## Objectifs du projet

L’application réunit dans une même interface la sélection du média, son aperçu, l’affichage des scores Real et Fake et, pour la vidéo, la consultation des scores par instant de prélèvement. L’équipe a construit une chaîne d’inférence locale sur CPU, une API et une interface reproductibles avec Docker Compose. Les tests automatisés et les essais en navigateur vérifient le fonctionnement de cette chaîne.

## Vision Transformer et provenance du modèle

Un Vision Transformer (ViT) divise l’image en blocs de taille fixe, projette les blocs en vecteurs et leur ajoute une information de position. L’encodeur Transformer utilise l’auto-attention pour traiter conjointement ces vecteurs. Dans la variante utilisée ici, la tête de classification transforme la représentation du jeton de classe en deux logits. L’article fondateur décrit le principe général du ViT. [Dosovitskiy et al., *An Image is Worth 16x16 Words*, ICLR 2021](https://arxiv.org/abs/2010.11929)

Le checkpoint `dima806/deepfake_vs_real_image_detection` est distribué par son éditeur sous licence Apache 2.0. À la révision `29e4cf9efc543845610045f6ba7e88e5cf9d9301`, sa configuration déclare `ViTForImageClassification`, une entrée RVB de 224 × 224 pixels, des blocs de 16 × 16 pixels, 12 couches, 12 têtes d’attention et une dimension interne de 768. L’entrée produit 196 blocs d’image avant l’ajout du jeton de classe. Les indices 0 et 1 correspondent respectivement à Real et Fake. [Configuration publiée à la révision utilisée](https://huggingface.co/dima806/deepfake_vs_real_image_detection/blob/29e4cf9efc543845610045f6ba7e88e5cf9d9301/config.json)

L’éditeur fournit les poids préentraînés. La contribution de l’équipe couvre l’intégration du checkpoint, l’acquisition et la vérification des artefacts, le traitement des médias, l’API, l’interface et la validation du système. L’équipe a utilisé les poids publiés tels quels dans cette version. Le téléchargeur vérifie la taille et le SHA-256 des poids Safetensors et des deux fichiers de configuration. FastAPI vérifie les fichiers au démarrage et charge le modèle depuis le disque. [Modèle épinglé](https://huggingface.co/dima806/deepfake_vs_real_image_detection/tree/29e4cf9efc543845610045f6ba7e88e5cf9d9301) · [Manifeste local](../../backend/app/inference/model_spec.py)

## Prétraitement et inférence d’une image

L’API accepte un fichier JPEG, PNG ou WebP par requête multipart. Le serveur contrôle la taille et le nombre de pixels décodés. Pillow applique l’orientation EXIF et convertit l’image en RVB. Le processeur du checkpoint redimensionne l’image à 224 × 224 pixels par interpolation bilinéaire, divise les valeurs des pixels par 255, puis normalise chaque canal avec une moyenne et un écart type de 0,5. PyTorch exécute le modèle sur CPU en mode inférence et applique un softmax aux logits. La classe affichée est Fake si le score Fake atteint 0,5, et Real sinon. [Décodage](../../backend/app/preprocessing/media.py) · [Détecteur](../../backend/app/inference/detector.py) · [Configuration du processeur](https://huggingface.co/dima806/deepfake_vs_real_image_detection/blob/29e4cf9efc543845610045f6ba7e88e5cf9d9301/preprocessor_config.json)

## Échantillonnage et agrégation d’une vidéo

Le serveur ouvre un fichier temporaire et utilise FFprobe pour lire le conteneur, les dimensions et la durée du premier flux vidéo exploitable. Il accepte MP4, MOV et WebM dans les limites configurées, fixées par défaut à 50 Mio et 60 secondes. Pour une durée utilisable $d$ en secondes, il choisit $n = \min(12, \lceil d \rceil)$ prélèvements avec la configuration par défaut. Les positions demandées à FFmpeg sont $i\,d/n$ pour $i$ allant de $0$ à $n-1$. FFmpeg extrait une image à chaque position. Il limite les dimensions de l’image intermédiaire à 512 pixels par côté en conservant ses proportions, puis la transmet au même détecteur que celui des images.

Le service calcule la moyenne arithmétique des scores de chaque classe et applique le seuil de 0,5 au score Fake agrégé. Le JSON contient les scores globaux, les scores individuels et les temps demandés lors de l’extraction. Le navigateur peut chercher ces positions dans l’aperçu lorsque le codec est lisible. Le dossier temporaire est nettoyé à la fin du traitement. [Extraction](../../backend/app/preprocessing/media.py) · [Agrégation et seuil](../../backend/app/inference/analysis.py)

## Architecture backend et frontend

FastAPI sépare la vivacité du service, la disponibilité du modèle et l’analyse des médias. Les routes d’analyse valident l’envoi et limitent le traitement à une analyse simultanée par processus serveur. Le décodage et l’inférence s’exécutent dans un thread. Pydantic structure la réponse. Le temps de traitement couvre le décodage, l’inférence et l’agrégation après réception du fichier. Le temps d’inférence cumule le prétraitement du modèle et la classification.

Le frontend repose sur Next.js App Router, React, TypeScript et Tailwind CSS. `DetectionWorkspace` tient l’état du fichier, de la disponibilité et de la requête active. `MediaPreview` affiche le fichier local, et `AnalysisResults` rend les scores et les temps prélevés. Les routes Next.js relaient les requêtes vers FastAPI. Le client valide la forme du JSON et réinitialise l’analyse quand l’utilisateur change de fichier ou de mode. [Architecture et séquences](../diagrammes.md) · [Contrat API](../../backend/README.md#analysis-api)

## Docker et intégration continue

Docker Compose isole Next.js et FastAPI sur un réseau local. Les images installent les dépendances depuis les fichiers de verrouillage. Les poids vérifiés restent sur l’hôte et le backend les monte en lecture seule. Dans GitHub Actions, les tâches frontend et backend s’exécutent en parallèle. La tâche d’intégration démarre ensuite Compose pour contrôler la vivacité et le relais des requêtes. La validation en navigateur avec les poids chargés complète ces contrôles. [Reproduction de la CI](../ci.md)

## Validation fonctionnelle

La validation du 3 décembre 2026 porte sur `main` au commit `ee995c5e16d1b2b3aed964f6936bdcee6c21d3a6`. Les deux services reconstruits avec Compose étaient sains. Les routes de disponibilité directe et relayée ont confirmé le chargement du modèle. Les quatre contrôles frontend et les 19 tests backend ont réussi. Les trois tâches de CI hébergée ont également réussi après la fusion. [Exécution GitHub Actions](https://github.com/SalahKhadir/Deepfake-Detection/actions/runs/47207493905)

| Mire synthétique | Résultat affiché | Observations |
| --- | --- | --- |
| Image PNG de 640 × 360 pixels | Real 67,6 %, Fake 32,4 % | HTTP 200, aperçu et scores vérifiés |
| Vidéo MP4 de 4 secondes | Real 68,8 %, Fake 31,2 % | HTTP 200, quatre images à 0, 1, 2 et 3 s, déplacement du lecteur vérifié |

Les essais couvrent aussi un PNG corrompu, une vidéo trop longue, les erreurs réseau simulées, la relance, la navigation au clavier et le rendu sur des largeurs de 320, 390, 820 et 1440 pixels. Quatre scans axe ont relevé zéro violation dans les états inspectés. Les mires servent à vérifier le fonctionnement de la chaîne. Leurs scores ne permettent aucune conclusion sur les performances du modèle. [Script de démonstration](demonstration.md)

## Évaluation scientifique en attente

**À compléter à partir des résultats expérimentaux de Soumia RACHIDI.** La branche d’évaluation contient l’outil hors ligne et ses tests. Le rapport final doit encore intégrer le corpus annoté, la provenance et les partitions des données, le protocole et les résultats effectivement obtenus. L’exactitude, la précision, le rappel, le score F1 et la matrice de confusion restent à renseigner après l’exécution du protocole. Les scores de validation fonctionnelle ci-dessus sont des sorties du modèle pour deux fichiers.

## Limites et perspectives

Le modèle peut produire des faux positifs et des faux négatifs. Les scores ne sont pas calibrés et le seuil de décision reste provisoire. La généralisation dépend des données et des types de manipulation rencontrés. Pour une vidéo, l’échantillonnage peut manquer une manipulation brève. Le système traite les images séparément et ne tient compte ni des relations temporelles entre elles ni du son. Les résultats constituent une indication, sans valeur de preuve forensique à eux seuls.

L’évaluation sur des données annotées permettra de décrire les erreurs et d’étudier l’effet du seuil. Des travaux ultérieurs pourront comparer différentes stratégies d’échantillonnage et évaluer l’apport de signaux temporels ou audio.

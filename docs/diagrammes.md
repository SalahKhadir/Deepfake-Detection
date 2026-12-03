# Diagrammes d’architecture

Les diagrammes décrivent la branche `main` au commit `ee995c5e16d1b2b3aed964f6936bdcee6c21d3a6`.

## Architecture globale

```mermaid
flowchart LR
  Browser["Navigateur · interface MédiaTrace"]

  subgraph Host["Poste hôte"]
    Artifacts["models/artifacts · checkpoint et configurations"]
    subgraph Network["Réseau Docker Compose"]
      Next["Next.js · page et routes relais"]
      API["FastAPI · validation et API"]
      CPU["Décodeurs et ViT sur CPU · processus backend"]
    end
  end

  Browser -->|"HTTP sur localhost:3000 par défaut"| Next
  Next -->|"HTTP serveur vers backend:8000"| API
  API -->|"Décoder et classer"| CPU
  Artifacts -->|"Montage /models en lecture seule"| CPU
```

Compose publie également FastAPI sur `127.0.0.1:8000` par défaut, notamment pour Swagger. Le navigateur utilise le même domaine que la page pour vérifier la disponibilité et envoyer les médias. Le téléchargement du checkpoint se fait avant l’exécution. [Configuration Compose](../compose.yaml) · [Relais Next.js](../frontend/src/lib/analysis-proxy.ts)

## Séquence image

```mermaid
sequenceDiagram
  actor User as Utilisateur
  participant UI as MédiaTrace dans le navigateur
  participant Next as Route Next.js
  participant API as FastAPI
  participant PIL as Décodage Pillow
  participant ViT as Processeur et ViT sur CPU

  User->>UI: Choisir une image, puis lancer l’analyse
  UI->>Next: POST /api/v1/analyze/image avec multipart file
  Next->>API: Relayer le flux et les en-têtes multipart
  alt Modèle disponible et fichier valide
    API->>PIL: Décoder, corriger l’orientation EXIF et convertir en RVB
    PIL-->>API: Image RVB
    API->>ViT: Prétraiter l’image et calculer les logits
    ViT-->>API: Scores Real et Fake après softmax
    API-->>Next: HTTP 200, classe au seuil de 0,5, scores, durées
    Next-->>UI: Relayer le JSON
    UI-->>User: Afficher la classe et les scores
  else Modèle indisponible, occupé ou média invalide
    API-->>Next: Réponse d’erreur avec detail
    Next-->>UI: Relayer le statut et le JSON
    UI-->>User: Afficher le message et conserver le fichier
  end
```

[Routes d’analyse](../backend/app/api/routes/analysis.py) · [Décodage de l’image](../backend/app/preprocessing/media.py) · [Inférence](../backend/app/inference/detector.py)

## Séquence vidéo

```mermaid
sequenceDiagram
  actor User as Utilisateur
  participant UI as MédiaTrace dans le navigateur
  participant Next as Route Next.js
  participant API as FastAPI et service d’analyse
  participant Tools as FFprobe et FFmpeg
  participant ViT as Processeur et ViT sur CPU

  User->>UI: Choisir une vidéo, puis lancer l’analyse
  UI->>Next: POST /api/v1/analyze/video avec multipart file
  Next->>API: Relayer le flux et les en-têtes multipart
  API->>API: Valider l’envoi et ouvrir un fichier temporaire
  API->>Tools: Interroger le flux vidéo avec FFprobe
  Tools-->>API: Conteneur, dimensions et durée
  API->>API: Vérifier les limites et calculer les temps d’échantillonnage
  loop Jusqu’à 12 images aux temps calculés
    API->>Tools: Chercher et décoder une image avec FFmpeg
    Tools-->>API: Image PNG dans le flux de sortie
    API->>ViT: Décoder en RVB, prétraiter puis classer sur CPU
    ViT-->>API: Scores Real et Fake
  end
  API->>API: Calculer la moyenne par classe et fermer le dossier temporaire
  API-->>Next: HTTP 200, classe, scores agrégés, temps et résultats par image
  Next-->>UI: Relayer le JSON
  UI-->>User: Afficher les scores et les temps de prélèvement
  opt Aperçu vidéo lisible dans le navigateur
    User->>UI: Sélectionner un temps dans le graphique
    UI->>UI: Régler currentTime sur ce temps
  end
```

Ce diagramme suit une analyse réussie. Si l’envoi ou le décodage échoue, l’API renvoie une erreur et le dossier temporaire est nettoyé lors de sa fermeture. [Échantillonnage et décodage vidéo](../backend/app/preprocessing/media.py) · [Agrégation](../backend/app/inference/analysis.py)

## Intégration continue

```mermaid
flowchart TD
  Trigger["Push sur main · PR vers main · lancement manuel"]
  Front["Frontend CI · construire l’image depuis le lockfile"]
  FrontChecks["Lint · types · formatage · build de production"]
  Back["Backend CI · construire l’image CPU depuis le lockfile"]
  BackChecks["Vérification du lockfile · Ruff · pytest"]
  Integrate["Integration CI · reconstruire et charger les deux images"]
  Compose["Démarrer Compose sans télécharger les poids du modèle"]
  Smoke["Vérifier les deux services, la page et la connectivité API"]

  Trigger --> Front --> FrontChecks --> Integrate
  Trigger --> Back --> BackChecks --> Integrate
  Integrate --> Compose --> Smoke
```

Les tâches frontend et backend s’exécutent en parallèle. Le contrôle Compose porte sur la vivacité des services et la connectivité du relais. L’inférence avec les poids installés relève de la validation navigateur. [Workflow GitHub Actions](../.github/workflows/ci.yml) · [Script de contrôle Compose](../.github/scripts/compose-smoke.sh)

## Relations entre les composants

```mermaid
flowchart TD
  Layout["RootLayout · styles et document en français"]
  Page["Home · page App Router"]
  Workspace["DetectionWorkspace · état, fichier et requête active"]
  Status["BackendStatus · disponibilité et relance"]
  Preview["MediaPreview · aperçu et métadonnées"]
  Results["AnalysisResults · classe, scores et durées"]
  Frames["FrameScores · scores vidéo par temps"]
  Method["Methodology · méthode et limites"]
  Client["detection-api.ts · requêtes et validation du JSON"]

  Layout --> Page
  Page --> Workspace
  Page -->|"Fournit comme contenu enfant"| Method
  Workspace --> Status
  Workspace --> Preview
  Workspace --> Results
  Workspace -->|"Rend le contenu enfant"| Method
  Workspace --> Client
  Results -->|"Résultat vidéo"| Frames
  Frames -.->|"Rappel de déplacement dans la vidéo"| Workspace
  Workspace -.->|"Utilise la référence du lecteur"| Preview
```

[Page](../frontend/src/app/page.tsx) · [Composants](../frontend/src/components/) · [Client API](../frontend/src/lib/detection-api.ts)

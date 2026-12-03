# Démonstration de MédiaTrace

Prévoir environ quatre minutes. Démarrer la pile et vérifier les médias avant la présentation. [Instructions de lancement](../../README.md#run-with-docker)

| Temps | Action | À dire |
| --- | --- | --- |
| 0:00–0:30 | Ouvrir MédiaTrace et montrer **Modèle prêt**. | « MédiaTrace analyse des images et de courtes vidéos. Le modèle préentraîné fonctionne sur le processeur du serveur local. » |
| 0:30–1:25 | Choisir **Analyse d’image**, charger le PNG et cliquer sur **Lancer l’analyse**. Montrer l’aperçu, la classe, les deux scores et les durées. | « Nous décodons et préparons l’image pour le Vision Transformer. La classe affichée résulte du score Fake et du seuil de décision. Les scores sont indicatifs et non calibrés. » |
| 1:25–2:40 | Passer à **Analyse de vidéo** et charger le MP4. Montrer les scores globaux, puis cliquer sur un temps dans **Images échantillonnées**. | « Nous classons chaque image prélevée séparément et calculons la moyenne des scores par classe. Ce tableau montre les scores aux temps analysés. Le lecteur se déplace au temps sélectionné. » |
| 2:40–3:30 | Ouvrir **Méthodologie**. | « L’éditeur fournit le modèle. Nous avons construit la chaîne de traitement des médias, l’API, l’interface et les contrôles d’intégration. L’échantillonnage peut manquer une manipulation brève, et le modèle n’analyse pas le son. » |
| 3:30–4:00 | Revenir aux résultats et rappeler le périmètre de la démonstration. | « Ces médias synthétiques démontrent le fonctionnement de l’application. La mesure des performances sur des médias annotés relève de l’évaluation scientifique en cours. » |

## Reproduire les médias de démonstration

Les deux fichiers sont des mires, sans données personnelles. Si FFmpeg est disponible sur le poste, les commandes suivantes génèrent le clip et en extraient une image. Garder les médias et captures en dehors du dépôt.

```sh
demo_dir="$(mktemp -d)"
ffmpeg -hide_banner -loglevel error -f lavfi \
  -i 'testsrc2=size=640x360:rate=24:duration=4' -vf 'hue=s=0.4' \
  -c:v libx264 -pix_fmt yuv420p "$demo_dir/test-signal.mp4"
ffmpeg -hide_banner -loglevel error -i "$demo_dir/test-signal.mp4" \
  -frames:v 1 "$demo_dir/test-signal.png"
printf '%s\n' "$demo_dir"
```

Si l’état du modèle est indisponible, vérifier les artefacts et la réponse de `/api/ready`. Faire la démonstration en direct une fois l’état **Modèle prêt** rétabli. Les captures documentent une exécution précédente.

const pipelines = [
  {
    title: "Image",
    steps: [
      "Décoder",
      "Préparer l’image",
      "Appliquer le ViT",
      "Lire les scores Real et Fake",
    ],
  },
  {
    title: "Vidéo",
    steps: [
      "Prélever des images",
      "Appliquer le ViT à chacune",
      "Moyenner les scores",
      "Déterminer la classe",
    ],
  },
];

export function Methodology() {
  return (
    <section
      className="methodology"
      id="methodologie"
      aria-labelledby="methodology-title"
      tabIndex={-1}
    >
      <div className="shell methodology-inner">
        <h2 id="methodology-title">Méthodologie</h2>
        <div className="pipelines">
          {pipelines.map(({ title, steps }) => (
            <div className="pipeline-row" key={title}>
              <h3>{title}</h3>
              <ol className="pipeline">
                {steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            </div>
          ))}
        </div>
        <div className="method-details">
          <section className="model-reference">
            <h3>Le modèle</h3>
            <p>
              Dima806 a préentraîné le Vision Transformer (ViT). L’équipe l’a
              intégré et poursuit son évaluation scientifique.
            </p>
            <dl className="model-spec">
              <div>
                <dt>Entrée</dt>
                <dd>Image RVB de 224 × 224 px</dd>
              </div>
              <div>
                <dt>Sortie</dt>
                <dd>Scores de classification Real et Fake</dd>
              </div>
              <div>
                <dt>Exécution</dt>
                <dd>PyTorch sur le processeur du serveur local</dd>
              </div>
            </dl>
            <a
              className="model-link"
              href="https://huggingface.co/dima806/deepfake_vs_real_image_detection"
            >
              Fiche du modèle sur Hugging Face
            </a>
          </section>
          <section className="model-limits">
            <h3>Limites du modèle</h3>
            <ul className="limitations">
              <li>
                Le modèle peut produire des faux positifs et des faux négatifs.
              </li>
              <li>
                Les scores ne sont pas calibrés et le seuil de décision reste
                provisoire.
              </li>
              <li>
                L’échantillonnage peut manquer une manipulation brève. Le modèle
                traite les images séparément, sans analyser leurs relations dans
                le temps ni le son.
              </li>
              <li>
                Les résultats sont indicatifs et ne constituent pas une preuve
                forensique.
              </li>
            </ul>
          </section>
        </div>
      </div>
    </section>
  );
}

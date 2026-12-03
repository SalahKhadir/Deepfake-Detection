import {
  ArrowUpRight,
  Cpu,
  Film,
  Image as ImageIcon,
  Info,
} from "lucide-react";

const pipelines = [
  {
    title: "Analyse d’image",
    icon: ImageIcon,
    steps: [
      "Envoi",
      "Décodage",
      "Prétraitement",
      "Inférence ViT",
      "Scores Real / Fake",
    ],
  },
  {
    title: "Analyse de vidéo",
    icon: Film,
    steps: [
      "Envoi",
      "Échantillonnage",
      "Inférence par image",
      "Moyenne des scores",
      "Classe finale",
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
        <p className="methodology-intro">
          Un même classifieur analyse les images et les images extraites des
          vidéos.
        </p>
        <div className="pipelines">
          {pipelines.map(({ title, icon: Icon, steps }) => (
            <div className="method-card" key={title}>
              <h3>
                <Icon size={18} aria-hidden="true" />
                {title}
              </h3>
              <ol className="pipeline">
                {steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            </div>
          ))}
        </div>
        <div className="method-details">
          <div className="method-card">
            <h3>
              <Cpu size={19} aria-hidden="true" />
              Le modèle
            </h3>
            <p>
              L’équipe a intégré le Vision Transformer préentraîné par dima806.
              L’évaluation scientifique du modèle est en cours.
            </p>
            <dl className="model-spec">
              <div>
                <dt>Entrée</dt>
                <dd>Image RVB de 224 × 224 px</dd>
              </div>
              <div>
                <dt>Sortie</dt>
                <dd>Classification binaire Real / Fake</dd>
              </div>
              <div>
                <dt>Exécution</dt>
                <dd>PyTorch sur CPU local, sans API d’inférence externe</dd>
              </div>
            </dl>
            <a
              className="model-link"
              href="https://huggingface.co/dima806/deepfake_vs_real_image_detection"
            >
              Modèle d’origine sur Hugging Face{" "}
              <ArrowUpRight size={15} aria-hidden="true" />
            </a>
          </div>
          <div className="method-card">
            <h3>
              <Info size={19} aria-hidden="true" />
              Limites du modèle
            </h3>
            <ul className="limitations">
              <li>
                Les prédictions peuvent contenir des faux positifs et des faux
                négatifs.
              </li>
              <li>
                Les scores sont non calibrés et le seuil de décision est
                provisoire.
              </li>
              <li>
                L’échantillonnage vidéo peut manquer une manipulation brève. Le
                modèle traite les images séparément, sans réseau temporel et
                sans analyse audio.
              </li>
              <li>
                Les résultats sont indicatifs et ne constituent pas une preuve
                forensique.
              </li>
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}

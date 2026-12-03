import {
  Activity,
  ChartNoAxesColumn,
  CircleAlert,
  CircleCheck,
  LoaderCircle,
} from "lucide-react";

import type { AnalysisResult } from "@/lib/detection-api";
import {
  formatMilliseconds,
  formatScore,
  formatSeconds,
  mediaOptions,
} from "@/lib/media";

export function AnalysisResults({
  result,
  processing,
  onSeek,
}: {
  result: AnalysisResult | null;
  processing: boolean;
  onSeek?: (timestamp: number) => void;
}) {
  const isFake = result?.prediction === "fake";
  const VerdictIcon = isFake ? CircleAlert : CircleCheck;

  return (
    <div className="results-column">
      <section className="panel result-panel" aria-labelledby="results-title">
        <div className="panel-heading">
          <span className="panel-icon">
            <Activity size={19} aria-hidden="true" />
          </span>
          <h2 id="results-title">Résultat de la détection</h2>
        </div>
        <div className="result-content" aria-busy={processing}>
          {!result ? (
            <div className="result-empty">
              <div className="result-symbol" aria-hidden="true">
                {processing ? (
                  <LoaderCircle className="spinner" size={27} />
                ) : (
                  <ChartNoAxesColumn size={28} />
                )}
              </div>
              <p className="empty-title">
                {processing ? "Analyse en cours" : "En attente d’un média"}
              </p>
              <p>
                {processing
                  ? "Le modèle analyse le fichier soumis. L’aperçu reste disponible pendant le traitement."
                  : "La classification et les scores du modèle apparaîtront ici après l’analyse."}
              </p>
            </div>
          ) : (
            <>
              <div className="verdict" data-prediction={result.prediction}>
                <VerdictIcon size={23} aria-hidden="true" />
                <div>
                  <p className="verdict-title">
                    {isFake
                      ? "Média potentiellement manipulé"
                      : "Média potentiellement authentique"}
                  </p>
                  <p>
                    Classe prédite
                    {result.media_type === "video" ? " (agrégée)" : ""} ·{" "}
                    <strong>{isFake ? "Fake" : "Real"}</strong>
                  </p>
                </div>
              </div>

              <h3 className="scores-heading">
                Scores de classification du modèle
              </h3>
              <div className="score-list">
                {(["real", "fake"] as const).map((label) => (
                  <div key={label} className="score" data-score={label}>
                    <div>
                      <span>{label === "real" ? "Real" : "Fake"}</span>
                      <strong>{formatScore(result.scores[label])}</strong>
                    </div>
                    <div className="score-track" aria-hidden="true">
                      <span
                        style={{ width: `${result.scores[label] * 100}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <dl className="result-metadata">
                <div>
                  <dt>Temps de traitement</dt>
                  <dd>{formatMilliseconds(result.processing_time_ms)}</dd>
                </div>
                <div>
                  <dt>Temps d’inférence</dt>
                  <dd>{formatMilliseconds(result.inference_time_ms)}</dd>
                </div>
                <div>
                  <dt>Type de média</dt>
                  <dd>{mediaOptions[result.media_type].label}</dd>
                </div>
                <div>
                  <dt>Images analysées</dt>
                  <dd>{result.frames_analyzed}</dd>
                </div>
                <div>
                  <dt>Architecture</dt>
                  <dd>{result.model.architecture}</dd>
                </div>
                <div className="model-name">
                  <dt>Modèle</dt>
                  <dd>{result.model.name}</dd>
                </div>
              </dl>
            </>
          )}
        </div>
        <p className="result-footnote">
          Les scores du modèle sont indicatifs et non calibrés.
        </p>
      </section>
      {result?.media_type === "video" && (
        <FrameScores result={result} onSeek={onSeek} />
      )}
    </div>
  );
}

function FrameScores({
  result,
  onSeek,
}: {
  result: AnalysisResult;
  onSeek?: (timestamp: number) => void;
}) {
  return (
    <section className="panel frame-panel" aria-labelledby="frames-title">
      <div className="panel-heading">
        <span className="panel-icon">
          <ChartNoAxesColumn size={19} aria-hidden="true" />
        </span>
        <div>
          <h2 id="frames-title">Images échantillonnées</h2>
          <p>
            {result.frames_analyzed}{" "}
            {result.frames_analyzed === 1 ? "image" : "images"} ·{" "}
            {onSeek
              ? "Sélectionnez un instant pour déplacer la lecture."
              : "Scores par instant d’échantillonnage."}
          </p>
        </div>
      </div>
      <div className="frame-content">
        <div className="frame-grid" aria-hidden="true">
          <span>Temps</span>
          <span>Score Fake</span>
          <span>Score Real</span>
        </div>
        <ol
          className="frame-chart"
          aria-label="Scores de classification par image échantillonnée"
        >
          {result.frames.map((frame) => {
            const time = formatSeconds(frame.timestamp_seconds);
            return (
              <li className="frame-grid frame-row" key={frame.frame_index}>
                {onSeek ? (
                  <button
                    type="button"
                    className="seek-button"
                    onClick={() => onSeek(frame.timestamp_seconds)}
                    aria-label={`Aller à ${time} dans la vidéo`}
                  >
                    {time}
                  </button>
                ) : (
                  <span>{time}</span>
                )}
                <span className="frame-fake">
                  <span className="sr-only">Score Fake · </span>
                  {formatScore(frame.fake_score)}
                  <span className="score-track" aria-hidden="true">
                    <span style={{ width: `${frame.fake_score * 100}%` }} />
                  </span>
                </span>
                <span>
                  <span className="sr-only">Score Real · </span>
                  {formatScore(frame.real_score)}
                </span>
              </li>
            );
          })}
        </ol>
        <p className="frame-note">
          La prédiction vidéo agrège les scores des images échantillonnées.
        </p>
      </div>
    </section>
  );
}

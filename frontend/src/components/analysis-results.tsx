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
  failed,
  onSeek,
}: {
  result: AnalysisResult | null;
  processing: boolean;
  failed: boolean;
  onSeek?: (timestamp: number) => void;
}) {
  const isFake = result?.prediction === "fake";

  return (
    <div className="results-column">
      <section className="result-panel" aria-labelledby="results-title">
        <div className="panel-heading">
          <h2 id="results-title">Résultat de l’analyse</h2>
        </div>
        <div className="result-content" aria-busy={processing}>
          {!result ? (
            <div className="result-empty">
              <p className="empty-title">
                {processing
                  ? "Analyse en cours"
                  : failed
                    ? "Analyse impossible"
                    : "Aucun résultat"}
              </p>
              <p>
                {processing
                  ? "Le modèle traite votre fichier."
                  : failed
                    ? "Consultez le message dans la zone de sélection du fichier."
                    : "Sélectionnez un fichier, puis lancez l’analyse."}
              </p>
            </div>
          ) : (
            <>
              <div className="verdict" data-prediction={result.prediction}>
                <div>
                  <p className="verdict-title">
                    {isFake
                      ? "Média potentiellement manipulé"
                      : "Média potentiellement authentique"}
                  </p>
                  <p>
                    {result.media_type === "video"
                      ? "Classe de la vidéo"
                      : "Classe de l’image"}{" "}
                    · <strong>{isFake ? "Fake" : "Real"}</strong>
                  </p>
                </div>
              </div>

              <h3 className="scores-heading">Scores du modèle</h3>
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
              <p className="result-footnote">
                Le modèle produit des scores indicatifs et non calibrés.
              </p>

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
        {result?.media_type === "video" && (
          <FrameScores result={result} onSeek={onSeek} />
        )}
      </section>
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
    <section className="frame-panel" aria-labelledby="frames-title">
      <div className="frame-heading">
        <h2 id="frames-title">Images échantillonnées</h2>
        <p>
          {result.frames_analyzed}{" "}
          {result.frames_analyzed === 1 ? "image analysée" : "images analysées"}
          {onSeek && " · Sélectionnez un temps pour accéder à ce passage."}
        </p>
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
          La classe de la vidéo dépend de la moyenne de ces scores.
        </p>
      </div>
    </section>
  );
}

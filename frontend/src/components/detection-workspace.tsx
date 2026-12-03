"use client";

import {
  ArrowRight,
  CircleAlert,
  Film,
  Image as ImageIcon,
  LoaderCircle,
  ScanLine,
  Upload,
} from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type DragEvent,
  type ReactNode,
} from "react";

import { AnalysisResults } from "@/components/analysis-results";
import { BackendStatus } from "@/components/backend-status";
import { MediaPreview } from "@/components/media-preview";
import {
  AnalysisError,
  analyzeMedia,
  checkReadiness,
  type AnalysisResult,
  type MediaType,
  type Readiness,
} from "@/lib/detection-api";
import { mediaOptions, validateMedia } from "@/lib/media";

type SelectedMedia = { file: File; url: string };

export function DetectionWorkspace({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<MediaType>("image");
  const [selection, setSelection] = useState<SelectedMedia | null>(null);
  const [readiness, setReadiness] = useState<Readiness>({ status: "checking" });
  const [readinessAttempt, setReadinessAttempt] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [selectionError, setSelectionError] = useState<string | null>(null);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [videoReady, setVideoReady] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const uploadButton = useRef<HTMLButtonElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const request = useRef<AbortController | null>(null);
  const options = mediaOptions[mode];

  useEffect(() => {
    const controller = new AbortController();
    void checkReadiness(controller.signal).then((next) => {
      if (!controller.signal.aborted) setReadiness(next);
    });
    return () => controller.abort();
  }, [readinessAttempt]);

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    return () => {
      if (selection) URL.revokeObjectURL(selection.url);
    };
  }, [selection]);

  function retryReadiness() {
    setReadiness({ status: "checking" });
    setReadinessAttempt((previous) => previous + 1);
  }

  function resetAnalysis() {
    request.current?.abort();
    request.current = null;
    setProcessing(false);
    setResult(null);
    setSelectionError(null);
    setAnalysisError(null);
  }

  function changeMode(next: MediaType) {
    if (next === mode) return;
    resetAnalysis();
    setDragging(false);
    setSelection(null);
    setVideoReady(false);
    setMode(next);
  }

  function selectFiles(files: FileList) {
    if (files.length === 0) return;
    const file = files[0];
    const validation =
      files.length > 1
        ? "Sélectionnez un seul fichier à la fois."
        : validateMedia(file, mode);
    if (validation) {
      setSelectionError(validation);
      uploadButton.current?.focus();
      return;
    }

    resetAnalysis();
    setVideoReady(false);
    setSelection({ file, url: URL.createObjectURL(file) });
    uploadButton.current?.focus();
  }

  function removeMedia() {
    resetAnalysis();
    setSelection(null);
    setVideoReady(false);
    uploadButton.current?.focus();
  }

  function receiveDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    selectFiles(event.dataTransfer.files);
  }

  async function submit() {
    if (!selection || request.current || readiness.status !== "ready") return;

    const controller = new AbortController();
    request.current = controller;
    setSelectionError(null);
    setAnalysisError(null);
    setResult(null);
    setProcessing(true);

    try {
      const next = await analyzeMedia(mode, selection.file, controller.signal);
      if (request.current === controller) setResult(next);
    } catch (error) {
      if (request.current !== controller) return;
      setAnalysisError(
        error instanceof AnalysisError
          ? error.message
          : "L’analyse a échoué. Réessayez.",
      );
      if (error instanceof AnalysisError && error.httpStatus === 503)
        retryReadiness();
    } finally {
      if (request.current === controller) {
        request.current = null;
        setProcessing(false);
      }
    }
  }

  function seekVideo(timestamp: number) {
    if (video.current && video.current.readyState >= 1) {
      video.current.currentTime = timestamp;
    }
  }

  return (
    <>
      <a className="skip-link" href="#analyse">
        Aller à l’analyse
      </a>
      <header className="app-header">
        <div className="shell header-inner">
          <a href="#analyse" className="brand">
            <span className="brand-mark">
              <ScanLine size={23} strokeWidth={2.1} aria-hidden="true" />
            </span>
            MédiaTrace
          </a>
          <nav aria-label="Navigation principale">
            <a href="#analyse">Analyse</a>
            <a href="#methodologie">Méthodologie</a>
          </nav>
          <BackendStatus status={readiness.status} onRetry={retryReadiness} />
        </div>
      </header>
      <main>
        <section
          className="shell workspace"
          id="analyse"
          aria-labelledby="workspace-title"
          tabIndex={-1}
        >
          <div className="workspace-intro">
            <p className="section-label">Forensique numérique</p>
            <h1 id="workspace-title">Détection de deepfakes</h1>
            <p>
              Analysez une image ou une vidéo pour repérer de possibles
              manipulations.
            </p>
          </div>
          <div className="workspace-grid">
            <section
              className="panel upload-panel"
              aria-labelledby="media-title"
            >
              <div className="panel-heading">
                <span className="panel-icon">
                  <Upload size={19} aria-hidden="true" />
                </span>
                <h2 id="media-title">Média à analyser</h2>
              </div>
              <div className="upload-body">
                <div
                  className="mode-switch"
                  role="group"
                  aria-label="Type d’analyse"
                >
                  {(["image", "video"] as const).map((item) => {
                    const Icon = item === "image" ? ImageIcon : Film;
                    return (
                      <button
                        key={item}
                        type="button"
                        aria-pressed={mode === item}
                        onClick={() => changeMode(item)}
                      >
                        <Icon size={17} aria-hidden="true" />
                        {item === "image"
                          ? "Analyse d’image"
                          : "Analyse de vidéo"}
                      </button>
                    );
                  })}
                </div>
                <input
                  hidden
                  ref={fileInput}
                  type="file"
                  accept={options.accept}
                  onChange={(event) => {
                    if (event.currentTarget.files)
                      selectFiles(event.currentTarget.files);
                    event.currentTarget.value = "";
                  }}
                />
                <div
                  className="drop-area"
                  data-dragging={dragging}
                  data-selected={selection !== null}
                  onDragOver={(event) => {
                    event.preventDefault();
                    event.dataTransfer.dropEffect = "copy";
                    if (event.dataTransfer.types.includes("Files"))
                      setDragging(true);
                  }}
                  onDragLeave={(event) => {
                    if (
                      !(event.relatedTarget instanceof Node) ||
                      !event.currentTarget.contains(event.relatedTarget)
                    ) {
                      setDragging(false);
                    }
                  }}
                  onDrop={receiveDrop}
                >
                  <div hidden={selection === null}>
                    {selection && (
                      <MediaPreview
                        key={selection.url}
                        file={selection.file}
                        url={selection.url}
                        mode={mode}
                        videoRef={video}
                        onVideoReady={setVideoReady}
                      />
                    )}
                  </div>
                  <div
                    hidden={selection !== null}
                    className="drop-instructions"
                  >
                    <span className="upload-symbol">
                      <Upload size={26} strokeWidth={1.7} aria-hidden="true" />
                    </span>
                    <p className="drop-title">
                      {mode === "image"
                        ? "Déposez votre image ici"
                        : "Déposez votre vidéo ici"}
                    </p>
                  </div>
                  <div className="file-actions">
                    <button
                      ref={uploadButton}
                      className="secondary-button"
                      type="button"
                      aria-describedby="upload-limits"
                      onClick={() => fileInput.current?.click()}
                    >
                      {selection
                        ? "Remplacer le fichier"
                        : "Parcourir les fichiers"}
                    </button>
                    {selection && (
                      <button
                        className="text-button"
                        type="button"
                        onClick={removeMedia}
                      >
                        Retirer
                      </button>
                    )}
                  </div>
                  <p id="upload-limits" className="upload-limits">
                    {options.formats} · {options.limits}
                  </p>
                </div>
                {selectionError && (
                  <p className="form-error" role="alert">
                    <CircleAlert size={17} aria-hidden="true" />
                    {selectionError}
                  </p>
                )}
                {analysisError && (
                  <p className="form-error" role="alert">
                    <CircleAlert size={17} aria-hidden="true" />
                    {analysisError}
                  </p>
                )}
                <div className="submit-area">
                  <button
                    type="button"
                    className="primary-button"
                    disabled={
                      !selection || processing || readiness.status !== "ready"
                    }
                    onClick={() => void submit()}
                  >
                    {processing
                      ? "Analyse en cours…"
                      : analysisError
                        ? "Réessayer l’analyse"
                        : "Lancer l’analyse"}
                    {processing ? (
                      <LoaderCircle
                        size={18}
                        className="spinner"
                        aria-hidden="true"
                      />
                    ) : (
                      <ArrowRight size={18} aria-hidden="true" />
                    )}
                  </button>
                  {readiness.status !== "ready" && selection && (
                    <p className="submit-note">
                      {readiness.status === "checking"
                        ? "Vérification de la disponibilité du modèle…"
                        : "Vérifiez l’état du modèle dans l’en-tête pour relancer l’analyse."}
                    </p>
                  )}
                </div>
              </div>
              <p className="upload-footnote">
                {mode === "video"
                  ? "Jusqu’à 12 images échantillonnées par vidéo."
                  : "Inférence sur le serveur local."}
              </p>
            </section>
            <AnalysisResults
              result={result}
              processing={processing}
              onSeek={videoReady ? seekVideo : undefined}
            />
          </div>
          <p className="sr-only" role="status">
            {processing
              ? "Le modèle analyse le fichier soumis."
              : result
                ? `Analyse terminée. Classe prédite · ${result.prediction === "real" ? "Real" : "Fake"}.`
                : ""}
          </p>
        </section>
        {children}
      </main>
    </>
  );
}

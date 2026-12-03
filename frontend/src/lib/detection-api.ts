import { isBackendHealth } from "@/lib/backend-health";

export type MediaType = "image" | "video";
type Scores = { real: number; fake: number };
type ModelInfo = { name: string; architecture: string };

export type FrameAnalysis = {
  frame_index: number;
  timestamp_seconds: number;
  fake_score: number;
  real_score: number;
};

export type AnalysisResult = {
  media_type: MediaType;
  prediction: "real" | "fake";
  scores: Scores;
  model: ModelInfo;
  processing_time_ms: number;
  inference_time_ms: number;
  frames_analyzed: number;
  frames: FrameAnalysis[];
};

export type Readiness =
  | { status: "checking" | "unavailable" | "unreachable" }
  | { status: "ready"; model: ModelInfo };

export class AnalysisError extends Error {
  constructor(
    message: string,
    readonly httpStatus?: number,
  ) {
    super(message);
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isScore(value: unknown): value is number {
  return typeof value === "number" && value >= 0 && value <= 1;
}

function isNonnegativeNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}

function isNonnegativeInteger(value: unknown): value is number {
  return isNonnegativeNumber(value) && Number.isInteger(value);
}

function isModel(value: unknown): value is ModelInfo {
  return (
    isRecord(value) &&
    typeof value.name === "string" &&
    typeof value.architecture === "string"
  );
}

function isFrame(value: unknown): value is FrameAnalysis {
  return (
    isRecord(value) &&
    isNonnegativeInteger(value.frame_index) &&
    isNonnegativeNumber(value.timestamp_seconds) &&
    isScore(value.real_score) &&
    isScore(value.fake_score)
  );
}

function isResult(value: unknown, mode: MediaType): value is AnalysisResult {
  return (
    isRecord(value) &&
    value.media_type === mode &&
    (value.prediction === "real" || value.prediction === "fake") &&
    isRecord(value.scores) &&
    isScore(value.scores.real) &&
    isScore(value.scores.fake) &&
    isModel(value.model) &&
    isNonnegativeInteger(value.processing_time_ms) &&
    isNonnegativeInteger(value.inference_time_ms) &&
    isNonnegativeInteger(value.frames_analyzed) &&
    Array.isArray(value.frames) &&
    value.frames.every(isFrame) &&
    (mode === "image"
      ? value.frames.length === 0 && value.frames_analyzed === 1
      : value.frames.length > 0 &&
        value.frames.length === value.frames_analyzed)
  );
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

export async function checkReadiness(signal: AbortSignal): Promise<Readiness> {
  try {
    const response = await fetch("/api/ready", {
      cache: "no-store",
      signal: AbortSignal.any([signal, AbortSignal.timeout(7_000)]),
    });
    const body = await readJson(response);

    if (
      response.ok &&
      isRecord(body) &&
      body.status === "ready" &&
      isModel(body.model)
    ) {
      return { status: "ready", model: body.model };
    }

    if (
      response.status === 503 &&
      isRecord(body) &&
      body.detail === "Detector model is unavailable."
    ) {
      return { status: "unavailable" };
    }
  } catch {
    if (signal.aborted) return { status: "unreachable" };
  }

  try {
    const response = await fetch("/api/health", {
      cache: "no-store",
      signal: AbortSignal.any([signal, AbortSignal.timeout(4_000)]),
    });
    if (response.ok && isBackendHealth(await readJson(response))) {
      return { status: "unavailable" };
    }
  } catch {
    // An unsuccessful liveness check leaves the service unreachable.
  }
  return { status: "unreachable" };
}

const errorMessages: Record<number, string> = {
  400: "Le fichier semble illisible ou endommagé.",
  408: "Le délai d’envoi est dépassé. Réessayez.",
  413: "Le média dépasse une limite de taille, de durée ou de résolution.",
  415: "Le format du média est incompatible.",
  422: "Le serveur n’a pas reçu de fichier complet et valide.",
  503: "Le service d’analyse est temporairement indisponible.",
  504: "Le délai de traitement est dépassé. Réessayez.",
};

const translatedDetails: Record<string, string> = {
  "Analysis backend is unavailable.":
    "Le service d’analyse est indisponible ou le délai de traitement est dépassé. Réessayez.",
  "Detector model is unavailable.":
    "Le modèle est indisponible. Vérifiez son état avant de réessayer.",
  "Detector is busy. Retry after the current upload completes.":
    "Le modèle traite déjà un média. Réessayez dans un instant.",
  "Upload exceeds the allowed size.": "Le fichier dépasse la taille autorisée.",
  "Image is corrupt or unreadable.": "L’image est illisible ou endommagée.",
  "Supported image formats are JPEG, PNG and WebP.":
    "Sélectionnez une image JPEG, PNG ou WebP.",
  "Supported video containers are MP4, MOV and WebM.":
    "Sélectionnez une vidéo MP4, MOV ou WebM.",
  "Image exceeds the decoded pixel limit.":
    "La résolution de l’image dépasse la limite autorisée.",
  "Video exceeds the decoded pixel limit.":
    "La résolution de la vidéo dépasse la limite autorisée.",
  "Video exceeds the maximum duration.":
    "La vidéo dépasse la durée maximale de 60 secondes.",
  "Missing or invalid video stream metadata.":
    "Les métadonnées du flux vidéo sont manquantes ou invalides.",
  "Video could not be decoded within the processing limits.":
    "Le serveur n’a pas pu décoder la vidéo dans les limites de traitement.",
  "Video has no decodable frame at a requested timestamp.":
    "Une image échantillonnée de la vidéo ne peut pas être décodée.",
  "Incomplete or invalid multipart upload.":
    "L’envoi du fichier est incomplet ou invalide.",
};

export async function analyzeMedia(
  mode: MediaType,
  file: File,
  signal: AbortSignal,
): Promise<AnalysisResult> {
  const data = new FormData();
  data.append("file", file);
  const deadline = AbortSignal.timeout(mode === "image" ? 65_000 : 185_000);

  try {
    const response = await fetch(`/api/v1/analyze/${mode}`, {
      method: "POST",
      body: data,
      signal: AbortSignal.any([signal, deadline]),
    });
    const body = await readJson(response);
    if (deadline.aborted) {
      throw new AnalysisError("Le délai de traitement est dépassé. Réessayez.");
    }

    if (!response.ok) {
      const detail =
        isRecord(body) && typeof body.detail === "string"
          ? body.detail.trim()
          : "";
      const message =
        errorMessages[response.status] ??
        `L’analyse a échoué (HTTP ${response.status}). Réessayez.`;
      throw new AnalysisError(
        detail
          ? (translatedDetails[detail] ??
              `${message} Détail du serveur · ${detail}`)
          : message,
        response.status,
      );
    }

    if (!isResult(body, mode)) {
      throw new AnalysisError(
        "Le serveur a renvoyé un résultat inattendu. Réessayez.",
      );
    }
    return body;
  } catch (error) {
    if (signal.aborted || error instanceof AnalysisError) throw error;
    if (deadline.aborted) {
      throw new AnalysisError("Le délai de traitement est dépassé. Réessayez.");
    }
    throw new AnalysisError(
      "La connexion au service d’analyse a échoué. Réessayez.",
    );
  }
}

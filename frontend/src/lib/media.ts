import type { MediaType } from "@/lib/detection-api";

const mebibyte = 1024 * 1024;
export const videoMaxSeconds = 60;
export const mediaOptions = {
  image: {
    label: "Image",
    formats: "JPG, PNG, WebP",
    accept: ".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp",
    extensions: [".jpg", ".jpeg", ".png", ".webp"],
    mimeTypes: ["image/jpeg", "image/png", "image/webp"],
    maxMiB: 10,
    limits: "10 Mio maximum",
  },
  video: {
    label: "Vidéo",
    formats: "MP4, MOV, WebM",
    accept: ".mp4,.mov,.webm,video/mp4,video/quicktime,video/webm",
    extensions: [".mp4", ".mov", ".webm"],
    mimeTypes: ["video/mp4", "video/quicktime", "video/webm"],
    maxMiB: 50,
    limits: "50 Mio et 60 s maximum",
  },
};

export function validateMedia(file: File, mode: MediaType): string | null {
  const options = mediaOptions[mode];
  const name = file.name.toLowerCase();
  if (file.size === 0)
    return "Ce fichier est vide. Sélectionnez un autre média.";
  if (file.size > options.maxMiB * mebibyte) {
    return `Le fichier dépasse la limite de ${options.maxMiB} Mio.`;
  }
  if (
    !options.mimeTypes.includes(file.type.toLowerCase()) &&
    !options.extensions.some((extension) => name.endsWith(extension))
  ) {
    return `Ce format est incompatible. Formats acceptés · ${options.formats}.`;
  }
  return null;
}

const decimal = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
const score = new Intl.NumberFormat("fr-FR", {
  style: "percent",
  maximumFractionDigits: 1,
});

export function formatSize(bytes: number): string {
  if (bytes >= mebibyte) return `${decimal.format(bytes / mebibyte)} Mio`;
  if (bytes >= 1024) return `${decimal.format(bytes / 1024)} Kio`;
  return `${decimal.format(bytes)} o`;
}

export function formatSeconds(seconds: number): string {
  return `${decimal.format(seconds)} s`;
}

export function formatMilliseconds(milliseconds: number): string {
  return milliseconds >= 1000
    ? formatSeconds(milliseconds / 1000)
    : `${decimal.format(milliseconds)} ms`;
}

export function formatScore(value: number): string {
  return score.format(value);
}

"use client";

import { Film, Image as ImageIcon } from "lucide-react";
import { useState, type RefObject } from "react";

import type { MediaType } from "@/lib/detection-api";
import {
  formatSeconds,
  formatSize,
  mediaOptions,
  videoMaxSeconds,
} from "@/lib/media";

type PreviewDetails = { width: number; height: number; duration?: number };

export function MediaPreview({
  file,
  url,
  mode,
  videoRef,
  onVideoReady,
}: {
  file: File;
  url: string;
  mode: MediaType;
  videoRef: RefObject<HTMLVideoElement | null>;
  onVideoReady: (ready: boolean) => void;
}) {
  const [details, setDetails] = useState<PreviewDetails>();
  const [previewFailed, setPreviewFailed] = useState(false);
  const Icon = mode === "image" ? ImageIcon : Film;

  function failPreview() {
    setPreviewFailed(true);
    setDetails(undefined);
    if (mode === "video") onVideoReady(false);
  }

  return (
    <div>
      <div className="preview-stage">
        {previewFailed ? (
          <div className="preview-fallback">
            <Icon size={24} aria-hidden="true" />
            <p>Aperçu indisponible dans ce navigateur.</p>
            <p>Vous pouvez quand même soumettre le fichier au détecteur.</p>
          </div>
        ) : mode === "image" ? (
          // A local object URL is already validated by the browser's image decoder.
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={url}
            alt="Aperçu de l’image sélectionnée"
            onLoad={({ currentTarget }) =>
              setDetails({
                width: currentTarget.naturalWidth,
                height: currentTarget.naturalHeight,
              })
            }
            onError={failPreview}
          />
        ) : (
          <video
            ref={videoRef}
            src={url}
            controls
            playsInline
            preload="metadata"
            aria-label="Aperçu de la vidéo sélectionnée"
            onLoadedMetadata={({ currentTarget }) => {
              const { videoWidth, videoHeight, duration } = currentTarget;
              setDetails({
                width: videoWidth,
                height: videoHeight,
                duration: Number.isFinite(duration) ? duration : undefined,
              });
              onVideoReady(true);
            }}
            onError={failPreview}
          />
        )}
      </div>
      <div className="file-details">
        <Icon size={19} aria-hidden="true" />
        <div>
          <p className="file-name">{file.name}</p>
          <ul className="file-meta" aria-label="Caractéristiques du fichier">
            <li>{mediaOptions[mode].label}</li>
            <li>{formatSize(file.size)}</li>
            {details && details.width > 0 && (
              <li>
                {details.width} × {details.height} px
              </li>
            )}
            {details?.duration !== undefined && (
              <li>{formatSeconds(details.duration)}</li>
            )}
          </ul>
        </div>
      </div>
      {details?.duration !== undefined &&
        details.duration > videoMaxSeconds && (
          <p className="duration-note">
            L’aperçu indique une durée supérieure à 60 s. Le serveur vérifiera
            la durée du fichier.
          </p>
        )}
    </div>
  );
}

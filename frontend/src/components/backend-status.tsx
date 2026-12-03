import { useRef } from "react";

import type { Readiness } from "@/lib/detection-api";

const statusMessages = {
  checking: "Vérification du modèle",
  ready: "Modèle prêt",
  unavailable: "Modèle indisponible",
  unreachable: "Serveur injoignable",
};

export function BackendStatus({
  status,
  onRetry,
}: {
  status: Readiness["status"];
  onRetry: () => void;
}) {
  const label = useRef<HTMLSpanElement>(null);

  return (
    <div className="readiness" data-state={status}>
      <span className="readiness-label" role="status" ref={label} tabIndex={-1}>
        <span className="status-dot" aria-hidden="true" />
        {statusMessages[status]}
      </span>
      {(status === "unavailable" || status === "unreachable") && (
        <button
          type="button"
          className="retry-button"
          onClick={() => {
            label.current?.focus();
            onRetry();
          }}
          aria-label="Réessayer la vérification du modèle"
        >
          Réessayer
        </button>
      )}
    </div>
  );
}

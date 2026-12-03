import { RotateCw } from "lucide-react";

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
  return (
    <div className="readiness" data-state={status}>
      <span className="readiness-label" role="status">
        <span className="status-dot" aria-hidden="true" />
        {statusMessages[status]}
      </span>
      {(status === "unavailable" || status === "unreachable") && (
        <button
          type="button"
          className="icon-button"
          onClick={onRetry}
          aria-label="Revérifier l’état du modèle"
          title="Réessayer"
        >
          <RotateCw size={15} aria-hidden="true" />
        </button>
      )}
    </div>
  );
}

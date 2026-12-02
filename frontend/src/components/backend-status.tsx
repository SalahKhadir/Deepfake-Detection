"use client";

import { CircleCheck } from "lucide-react";
import { useEffect, useState } from "react";

import { isBackendHealth } from "@/lib/backend-health";

const statusMessages = {
  checking: "Checking backend connection…",
  connected: "Backend connected",
  unavailable: "Backend unavailable",
} as const;

export function BackendStatus() {
  const [status, setStatus] = useState<keyof typeof statusMessages>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function check() {
      let connected = false;
      try {
        const response = await fetch("/api/health", {
          cache: "no-store",
          signal: AbortSignal.any([
            controller.signal,
            AbortSignal.timeout(5_000),
          ]),
        });
        connected = response.ok && isBackendHealth(await response.json());
      } catch {
        // Keep the unavailable state for connection and response errors.
      }

      if (!controller.signal.aborted) {
        setStatus(connected ? "connected" : "unavailable");
      }
    }

    void check();
    return () => controller.abort();
  }, [attempt]);

  function retry() {
    setStatus("checking");
    setAttempt((previous) => previous + 1);
  }

  return (
    <div className="mt-6 flex flex-wrap items-center gap-3 text-sm">
      <p role="status" className="flex items-center gap-2">
        {status === "connected" && (
          <CircleCheck aria-hidden="true" className="size-4" />
        )}
        {statusMessages[status]}
      </p>
      <button
        type="button"
        onClick={retry}
        disabled={status === "checking"}
        className="rounded-md border px-2 py-1 hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50"
      >
        Retry connection
      </button>
    </div>
  );
}

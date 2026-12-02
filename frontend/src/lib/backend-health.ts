type BackendHealth = {
  status: "ok";
  service: "deepfake-detection-api";
};

export function isBackendHealth(value: unknown): value is BackendHealth {
  return (
    typeof value === "object" &&
    value !== null &&
    "status" in value &&
    value.status === "ok" &&
    "service" in value &&
    value.service === "deepfake-detection-api"
  );
}

import { isBackendHealth } from "@/lib/backend-health";

export const dynamic = "force-dynamic";

const headers = { "Cache-Control": "no-store" };

function unavailable() {
  return Response.json({ status: "unavailable" }, { status: 503, headers });
}

export async function GET() {
  const backendUrl = process.env.BACKEND_INTERNAL_URL;
  if (!backendUrl) return unavailable();

  try {
    const response = await fetch(new URL("/health", backendUrl), {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(2_000),
    });

    if (!response.ok) return unavailable();

    const payload: unknown = await response.json();
    if (!isBackendHealth(payload)) return unavailable();

    const { status, service } = payload;
    return Response.json({ status, service }, { headers });
  } catch {
    return unavailable();
  }
}

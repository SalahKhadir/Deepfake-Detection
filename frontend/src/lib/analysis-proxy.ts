type AnalysisPath =
  "/ready" | "/api/v1/analyze/image" | "/api/v1/analyze/video";

const timeouts: Record<AnalysisPath, number> = {
  "/ready": 5_000,
  "/api/v1/analyze/image": 60_000,
  "/api/v1/analyze/video": 180_000,
};

export async function forwardAnalysis(
  request: Request,
  path: AnalysisPath,
): Promise<Response> {
  const headers = new Headers();
  const options: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers,
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.any([
      request.signal,
      AbortSignal.timeout(timeouts[path]),
    ]),
  };

  if (path !== "/ready") {
    for (const name of ["content-type", "content-length"]) {
      const value = request.headers.get(name);
      if (value !== null) headers.set(name, value);
    }
    if (request.body) {
      options.body = request.body;
      options.duplex = "half";
    }
  }

  try {
    const base = process.env.BACKEND_INTERNAL_URL ?? "http://backend:8000";
    const response = await fetch(new URL(path, base), options);
    return new Response(response.body, {
      status: response.status,
      headers: {
        "content-type":
          response.headers.get("content-type") ?? "application/json",
        "cache-control": "no-store",
      },
    });
  } catch {
    return Response.json(
      { detail: "Analysis backend is unavailable." },
      { status: 503, headers: { "cache-control": "no-store" } },
    );
  }
}

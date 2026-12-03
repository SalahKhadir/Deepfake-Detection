import { forwardAnalysis } from "@/lib/analysis-proxy";

export function POST(request: Request) {
  return forwardAnalysis(request, "/api/v1/analyze/video");
}

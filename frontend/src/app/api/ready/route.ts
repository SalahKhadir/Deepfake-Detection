import { forwardAnalysis } from "@/lib/analysis-proxy";

export function GET(request: Request) {
  return forwardAnalysis(request, "/ready");
}

import { CircleCheck } from "lucide-react";

export default function Home() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <h1 className="text-3xl font-semibold">Deepfake Detection</h1>
      <p className="mt-4 text-muted-foreground">
        An EMSI Rabat Deep Learning project investigating how to detect
        manipulated images and videos.
      </p>
      <p className="mt-6 flex items-center gap-2 text-sm">
        <CircleCheck aria-hidden="true" className="size-4" />
        Frontend scaffold operational
      </p>
    </main>
  );
}

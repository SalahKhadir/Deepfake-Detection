import { DetectionWorkspace } from "@/components/detection-workspace";
import { Methodology } from "@/components/methodology";

export default function Home() {
  return (
    <>
      <DetectionWorkspace>
        <Methodology />
      </DetectionWorkspace>
      <footer className="app-footer">
        <div className="shell">
          <strong>MédiaTrace</strong>
          <span>Projet académique · Salah KHADIR et Soumia RACHIDI</span>
        </div>
      </footer>
    </>
  );
}

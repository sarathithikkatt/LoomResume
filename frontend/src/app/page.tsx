import { Suspense } from "react";
import { WorkspaceShell } from "@/components/WorkspaceShell";

export default function Home() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-neutral-950 text-neutral-400 flex items-center justify-center text-sm">
          Loading LoomResume Studio...
        </div>
      }
    >
      <WorkspaceShell />
    </Suspense>
  );
}

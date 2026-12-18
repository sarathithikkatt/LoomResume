"use client";

import { useState } from "react";
import { AlertCircle, Code, MessageSquare } from "lucide-react";
import { api } from "@/lib/api";
import type { GapProject, JDAnalysis, MockInterview, VaultData } from "@/lib/types";
import { GapBlueprintCard } from "./GapBlueprintCard";
import { MockInterviewCard } from "./MockInterviewCard";

interface AgentsTabProps {
  vault: VaultData | null;
  jdAnalysis: JDAnalysis | null;
  gapProject: GapProject | null;
  setGapProject: (gp: GapProject | null) => void;
  mockInterview: MockInterview | null;
  setMockInterview: (mi: MockInterview | null) => void;
  onToast: (message: string) => void;
}

export function AgentsTab({
  vault,
  jdAnalysis,
  gapProject,
  setGapProject,
  mockInterview,
  setMockInterview,
  onToast,
}: AgentsTabProps) {
  const [loadingGap, setLoadingGap] = useState(false);
  const [loadingInterview, setLoadingInterview] = useState(false);
  const [streamPreview, setStreamPreview] = useState("");

  async function handleArchitectGap() {
    if (!vault?.user || !jdAnalysis) {
      onToast("Please analyze a job description first.");
      return;
    }
    setLoadingGap(true);
    setStreamPreview("");
    try {
      await api.streamGapProject(jdAnalysis.session_id, vault.user.id, (evt) => {
        if (evt.type === "chunk" && typeof evt.delta === "string") {
          setStreamPreview((prev) => prev + evt.delta);
        } else if (evt.type === "complete") {
          setGapProject(evt as unknown as GapProject);
          setStreamPreview("");
        } else if (evt.type === "error" && typeof evt.error === "string") {
          throw new Error(evt.error);
        }
      });
    } catch (err: unknown) {
      onToast("Project architecting error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setLoadingGap(false);
    }
  }

  async function handleGenerateInterview() {
    if (!vault?.user || !jdAnalysis) {
      onToast("Please analyze a job description first.");
      return;
    }
    setLoadingInterview(true);
    setStreamPreview("");
    try {
      await api.streamMockInterview(jdAnalysis.session_id, vault.user.id, (evt) => {
        if (evt.type === "chunk" && typeof evt.delta === "string") {
          setStreamPreview((prev) => prev + evt.delta);
        } else if (evt.type === "complete") {
          setMockInterview(evt as unknown as MockInterview);
          setStreamPreview("");
        } else if (evt.type === "error" && typeof evt.error === "string") {
          throw new Error(evt.error);
        }
      });
    } catch (err: unknown) {
      onToast("Mock interview error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setLoadingInterview(false);
    }
  }

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div>
        <h2 className="text-xl font-bold text-white">Gap-Filler Projects &amp; Mock Interviewing</h2>
        <p className="text-sm text-neutral-400">
          Bridge identified skill gaps with evidence-based architecture blueprints and bar-raiser
          interview prep.
        </p>
      </div>

      <div className="flex gap-3">
        <button
          onClick={handleArchitectGap}
          disabled={loadingGap || !jdAnalysis}
          className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition disabled:opacity-50"
        >
          <Code className="h-4 w-4" />
          {loadingGap ? "Architecting Project..." : "Architect Gap-Filler Project"}
        </button>

        <button
          onClick={handleGenerateInterview}
          disabled={loadingInterview || !jdAnalysis}
          className="flex items-center gap-2 px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition disabled:opacity-50"
        >
          <MessageSquare className="h-4 w-4" />
          {loadingInterview ? "Generating Questions..." : "Generate Mock Interview Questions"}
        </button>
      </div>

      {!jdAnalysis && (
        <div className="p-4 rounded-lg bg-amber-950/40 border border-amber-800/40 text-amber-300 text-xs flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          Please analyze a Job Description in the &quot;JD Match &amp; Refract&quot; tab first so
          the agents know which skills to target!
        </div>
      )}

      {streamPreview && (
        <pre className="p-4 rounded-xl bg-neutral-950 border border-neutral-800 text-[11px] text-neutral-400 font-mono whitespace-pre-wrap max-h-40 overflow-y-auto">
          {streamPreview}
        </pre>
      )}

      {gapProject && <GapBlueprintCard gapProject={gapProject} />}
      {mockInterview && <MockInterviewCard mockInterview={mockInterview} />}
    </div>
  );
}

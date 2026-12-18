"use client";

import { useState } from "react";
import { FileText, RefreshCw, Sparkles, Target } from "lucide-react";
import { api } from "@/lib/api";
import type { JDAnalysis, JDScore, RefractionResult, VaultData } from "@/lib/types";
import { RefractionDiffCard } from "./RefractionDiffCard";
import { ScoreBreakdownCard } from "./ScoreBreakdownCard";

const LENSES = [
  {
    id: "platform",
    name: "Platform Engineering",
    desc: "Scalability, API architecture, developer experience",
  },
  {
    id: "infrastructure",
    name: "Infrastructure / DevOps",
    desc: "Cloud architecture, CI/CD, reliability, SRE",
  },
  {
    id: "leadership",
    name: "Team Leadership",
    desc: "Mentorship, cross-functional collaboration, ownership",
  },
  {
    id: "business_impact",
    name: "Business Impact",
    desc: "Revenue, cost reduction, efficiency, measurable ROI",
  },
  {
    id: "data_engineering",
    name: "Data Engineering",
    desc: "Pipelines, data modeling, ETL, streaming",
  },
  {
    id: "security",
    name: "Security & Compliance",
    desc: "Access control, hardening, compliance, threat mitigation",
  },
];

interface JDMatchTabProps {
  vault: VaultData | null;
  jdText: string;
  setJdText: (text: string) => void;
  jdAnalysis: JDAnalysis | null;
  jdScore: JDScore | null;
  selectedLens: string;
  setSelectedLens: (lens: string) => void;
  refractions: Record<string, RefractionResult>;
  setRefractions: React.Dispatch<React.SetStateAction<Record<string, RefractionResult>>>;
  generatingResume: boolean;
  onAnalyzeJD: () => Promise<void>;
  analyzingJD: boolean;
  onGenerateResume: () => Promise<void>;
  onToast: (message: string) => void;
}

export function JDMatchTab({
  vault,
  jdText,
  setJdText,
  jdAnalysis,
  jdScore,
  selectedLens,
  setSelectedLens,
  refractions,
  setRefractions,
  generatingResume,
  onAnalyzeJD,
  analyzingJD,
  onGenerateResume,
  onToast,
}: JDMatchTabProps) {
  const [refractingNodeId, setRefractingNodeId] = useState<string | null>(null);
  const [batchStreaming, setBatchStreaming] = useState(false);
  const [nodeStatuses, setNodeStatuses] = useState<Record<string, string>>({});

  async function handleRefractSingle(nodeId: string) {
    if (!vault?.user) return;
    setRefractingNodeId(nodeId);
    try {
      const res = await api.refractNode(nodeId, selectedLens, vault.user.id);
      setRefractions((prev) => ({ ...prev, [nodeId]: res }));
    } catch (err: unknown) {
      onToast("Refraction error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setRefractingNodeId(null);
    }
  }

  async function handleStreamBatchRefract() {
    if (!vault?.user || !jdAnalysis) return;
    setBatchStreaming(true);
    setNodeStatuses({});
    try {
      await api.streamRefractForJD(
        jdAnalysis.session_id,
        { user_id: vault.user.id, lens: selectedLens, top_k: 6 },
        (evt) => {
          const nid = typeof evt.node_id === "string" ? evt.node_id : "";
          if (evt.type === "node_started" && nid) {
            setRefractingNodeId(nid);
            setNodeStatuses((prev) => ({ ...prev, [nid]: "Starting..." }));
          } else if (evt.type === "progress" && nid) {
            const attempt = typeof evt.attempt === "number" ? evt.attempt : 1;
            const status = typeof evt.status === "string" ? evt.status : "generating";
            setNodeStatuses((prev) => ({
              ...prev,
              [nid]: `${status === "retrying" ? "Retrying" : "Attempt"} ${attempt}`,
            }));
          } else if (evt.type === "node_complete" && nid && evt.result) {
            setRefractions((prev) => ({
              ...prev,
              [nid]: evt.result as unknown as RefractionResult,
            }));
            setNodeStatuses((prev) => ({ ...prev, [nid]: "Completed" }));
          } else if (evt.type === "error" && nid) {
            setNodeStatuses((prev) => ({ ...prev, [nid]: "Error" }));
          } else if (evt.type === "done") {
            setRefractingNodeId(null);
          }
        }
      );
    } catch (err: unknown) {
      onToast("Batch stream error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setBatchStreaming(false);
      setRefractingNodeId(null);
    }
  }

  const candidateItems: Array<{
    id?: string;
    node_id?: string;
    company: string;
    role: string;
    raw_text: string;
    similarity?: number;
  }> = jdScore?.top_matches || vault?.nodes || [];

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div>
        <h2 className="text-xl font-bold text-white">JD Contextualization &amp; Role Refraction</h2>
        <p className="text-sm text-neutral-400">
          Analyze target job descriptions, evaluate hybrid alignment scores, and reframe achievements.
        </p>
      </div>

      {/* JD Input Card */}
      <div className="p-5 rounded-xl bg-neutral-900 border border-neutral-800 space-y-4">
        <label className="block text-xs font-semibold text-neutral-400 uppercase tracking-wider">
          Target Job Description
        </label>
        <textarea
          value={jdText}
          onChange={(e) => setJdText(e.target.value)}
          placeholder="Paste target Job Description here (responsibilities, technical requirements, keywords)..."
          rows={6}
          className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-3 text-sm text-neutral-200 placeholder-neutral-600 focus:outline-none focus:border-indigo-500 font-mono"
        />
        <div className="flex items-center justify-between">
          <button
            onClick={() =>
              setJdText(
                `We are looking for a Senior Staff Platform Engineer to scale our distributed cloud systems.
Requirements:
- Deep expertise in AWS, Kubernetes, ECS, and Terraform
- High-throughput messaging with Kafka or SQS
- Python or Go microservices architecture
- Zero-downtime CI/CD and observability (Prometheus, OpenTelemetry)
- Mentorship and cross-functional leadership`
              )
            }
            className="text-xs text-neutral-500 hover:text-neutral-300 underline"
          >
            Load Sample Senior Platform JD
          </button>
          <button
            onClick={onAnalyzeJD}
            disabled={analyzingJD || !jdText.trim()}
            className="flex items-center gap-2 px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition disabled:opacity-50"
          >
            {analyzingJD ? (
              <>
                <RefreshCw className="h-4 w-4 animate-spin" />
                Analyzing via LLM &amp; pgvector...
              </>
            ) : (
              <>
                <Target className="h-4 w-4" />
                Analyze &amp; Match JD
              </>
            )}
          </button>
        </div>
      </div>

      {jdScore && <ScoreBreakdownCard jdScore={jdScore} />}

      {/* Lens Selector */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-white">Select Refraction Lens</h3>
          <div className="flex items-center gap-2">
            <button
              onClick={handleStreamBatchRefract}
              disabled={!jdAnalysis || batchStreaming}
              className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {batchStreaming ? "Streaming Batch Refraction..." : "Stream Batch Refract All"}
            </button>
            <button
              onClick={onGenerateResume}
              disabled={!jdAnalysis || generatingResume}
              className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium transition disabled:opacity-50"
            >
              <FileText className="h-3.5 w-3.5" />
              Generate Tailored Resume &amp; PDF
            </button>
          </div>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
          {LENSES.map((l) => (
            <button
              key={l.id}
              onClick={() => setSelectedLens(l.id)}
              className={`p-3 rounded-xl border text-left transition ${
                selectedLens === l.id
                  ? "bg-indigo-600/15 border-indigo-500 text-white"
                  : "bg-neutral-900 border-neutral-800 text-neutral-400 hover:border-neutral-700"
              }`}
            >
              <div className="text-xs font-bold">{l.name}</div>
              <div className="text-[11px] text-neutral-500 mt-1">{l.desc}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Experience Nodes for Refraction */}
      <div className="space-y-4">
        <h3 className="text-sm font-semibold text-white">
          Relevant Experience Nodes (Ranked by JD Match)
        </h3>
        <div className="space-y-3">
          {candidateItems.slice(0, 6).map((item) => {
            const nodeId = item.node_id || item.id;
            if (!nodeId) return null;
            return (
              <RefractionDiffCard
                key={nodeId}
                nodeId={nodeId}
                company={item.company}
                role={item.role}
                rawText={item.raw_text}
                similarity={item.similarity}
                selectedLens={selectedLens}
                refraction={refractions[nodeId]}
                isRefracting={refractingNodeId === nodeId}
                progressStatus={nodeStatuses[nodeId]}
                onRefract={handleRefractSingle}
              />
            );
          })}
        </div>
      </div>
    </div>
  );
}

"use client";

import { AlertCircle, CheckCircle, Sparkles } from "lucide-react";
import type { RefractionResult } from "@/lib/types";

interface RefractionDiffCardProps {
  nodeId: string;
  company: string;
  role: string;
  rawText: string;
  similarity?: number;
  selectedLens: string;
  refraction?: RefractionResult;
  isRefracting: boolean;
  progressStatus?: string;
  onRefract: (nodeId: string) => void;
}

export function RefractionDiffCard({
  nodeId,
  company,
  role,
  rawText,
  similarity,
  selectedLens,
  refraction,
  isRefracting,
  progressStatus,
  onRefract,
}: RefractionDiffCardProps) {
  return (
    <div className="p-5 rounded-xl bg-neutral-900/70 border border-neutral-800 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold text-neutral-300">
          {company} &mdash; {role}
        </span>
        <div className="flex items-center gap-2">
          {progressStatus && (
            <span className="text-[11px] px-2 py-0.5 rounded bg-indigo-950/60 text-indigo-300 border border-indigo-800/40">
              {progressStatus}
            </span>
          )}
          {similarity !== undefined && (
            <span className="text-xs px-2 py-0.5 rounded bg-sky-950/60 text-sky-400 border border-sky-800/40">
              Similarity: {(similarity * 100).toFixed(1)}%
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="p-3 rounded-lg bg-neutral-950 border border-neutral-850">
          <span className="text-[11px] font-semibold text-neutral-500 uppercase tracking-wider block mb-1">
            Raw Vault Text
          </span>
          <p className="text-xs text-neutral-300 leading-relaxed">{rawText}</p>
        </div>

        <div className="p-3 rounded-lg bg-neutral-950 border border-neutral-850">
          <span className="text-[11px] font-semibold text-indigo-400 uppercase tracking-wider block mb-1">
            Refracted ({selectedLens.toUpperCase()})
          </span>
          {refraction ? (
            <div>
              <p className="text-xs text-white leading-relaxed font-medium">
                {refraction.reframed_text}
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                {refraction.used_fallback ? (
                  <span className="px-2 py-0.5 rounded bg-amber-950/70 text-amber-300 border border-amber-800/50 flex items-center gap-1">
                    <AlertCircle className="h-3 w-3" /> Fallback to Raw Text
                  </span>
                ) : refraction.verification.passed ? (
                  <span className="px-2 py-0.5 rounded bg-emerald-950/70 text-emerald-400 border border-emerald-800/50 flex items-center gap-1">
                    <CheckCircle className="h-3 w-3" /> Verified
                  </span>
                ) : (
                  <span className="px-2 py-0.5 rounded bg-rose-950/70 text-rose-400 border border-rose-800/50 flex items-center gap-1">
                    <AlertCircle className="h-3 w-3" /> Verification Failed
                  </span>
                )}
                {refraction.verification.facts.numeric_preservation !== undefined && (
                  <span className="px-1.5 py-0.5 rounded bg-neutral-900 text-neutral-300 border border-neutral-800">
                    Metrics: {(refraction.verification.facts.numeric_preservation * 100).toFixed(0)}%
                  </span>
                )}
                {refraction.verification.facts.tech_preservation !== undefined && (
                  <span className="px-1.5 py-0.5 rounded bg-neutral-900 text-neutral-300 border border-neutral-800">
                    Tech: {(refraction.verification.facts.tech_preservation * 100).toFixed(0)}%
                  </span>
                )}
                <span className="text-neutral-500">
                  Similarity: {(refraction.verification.diff.similarity_ratio * 100).toFixed(0)}%
                  &bull; Attempts: {refraction.attempts}
                </span>
              </div>
              {refraction.fallback_reason && (
                <div className="mt-1.5 text-[11px] text-amber-300/90">
                  {refraction.fallback_reason}
                </div>
              )}
            </div>
          ) : (
            <div className="h-full flex items-center justify-center text-xs text-neutral-600">
              Not refracted yet. Click Refract below.
            </div>
          )}
        </div>
      </div>

      <div className="flex justify-end">
        <button
          onClick={() => onRefract(nodeId)}
          disabled={isRefracting}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition disabled:opacity-50"
        >
          <Sparkles className="h-3.5 w-3.5" />
          {isRefracting ? "Refracting with Diff Guardrails..." : "Refract through " + selectedLens}
        </button>
      </div>
    </div>
  );
}

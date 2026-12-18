"use client";

import type { JDScore } from "@/lib/types";

interface ScoreBreakdownCardProps {
  jdScore: JDScore;
}

export function ScoreBreakdownCard({ jdScore }: ScoreBreakdownCardProps) {
  return (
    <>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-5 rounded-xl bg-neutral-900 border border-neutral-800 flex flex-col justify-between">
          <span className="text-xs font-semibold text-neutral-400 uppercase tracking-wider">
            Overall Match
          </span>
          <div className="text-4xl font-extrabold text-white mt-2">{jdScore.overall_score}%</div>
          <span className="text-xs text-neutral-500 mt-1">
            Weighted 60% semantic + 40% lexical
          </span>
        </div>

        <div className="p-5 rounded-xl bg-neutral-900 border border-neutral-800 flex flex-col justify-between">
          <span className="text-xs font-semibold text-neutral-400 uppercase tracking-wider">
            Semantic Similarity
          </span>
          <div className="text-4xl font-extrabold text-sky-400 mt-2">
            {jdScore.semantic_score}%
          </div>
          <span className="text-xs text-neutral-500 mt-1">pgvector HNSW Cosine Overlap</span>
        </div>

        <div className="p-5 rounded-xl bg-neutral-900 border border-neutral-800 flex flex-col justify-between">
          <span className="text-xs font-semibold text-neutral-400 uppercase tracking-wider">
            ATS Keyword Match
          </span>
          <div className="text-4xl font-extrabold text-indigo-400 mt-2">
            {jdScore.keyword_score}%
          </div>
          <span className="text-xs text-neutral-500 mt-1">Alias-Normalized Tech Coverage</span>
        </div>
      </div>

      <div className="p-5 rounded-xl bg-neutral-900 border border-neutral-800 space-y-4">
        <h3 className="text-sm font-semibold text-white">Keyword Gap Breakdown</h3>
        <div>
          <span className="text-xs font-medium text-emerald-400 block mb-2">
            ✓ Present in Profile ({jdScore.present_keywords.length})
          </span>
          <div className="flex flex-wrap gap-1.5">
            {jdScore.present_keywords.map((k, i) => (
              <span
                key={i}
                className="text-xs px-2 py-0.5 rounded-md bg-emerald-950/60 text-emerald-300 border border-emerald-800/50"
              >
                {k}
              </span>
            ))}
          </div>
        </div>

        {jdScore.missing_keywords.length > 0 && (
          <div className="pt-2 border-t border-neutral-800">
            <span className="text-xs font-medium text-amber-400 block mb-2">
              ⚠ Missing Gaps ({jdScore.missing_keywords.length})
            </span>
            <div className="flex flex-wrap gap-1.5">
              {jdScore.missing_keywords.map((k, i) => (
                <span
                  key={i}
                  className="text-xs px-2 py-0.5 rounded-md bg-amber-950/60 text-amber-300 border border-amber-800/50"
                >
                  {k}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </>
  );
}

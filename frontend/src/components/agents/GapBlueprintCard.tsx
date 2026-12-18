"use client";

import type { GapProject } from "@/lib/types";

interface GapBlueprintCardProps {
  gapProject: GapProject;
}

export function GapBlueprintCard({ gapProject }: GapBlueprintCardProps) {
  return (
    <div className="p-6 rounded-xl bg-neutral-900 border border-neutral-800 space-y-5">
      <div className="flex items-center justify-between border-b border-neutral-800 pb-4">
        <div>
          <span className="text-xs font-semibold text-indigo-400 uppercase tracking-wider">
            Tailored Architecture Blueprint
          </span>
          <h3 className="text-lg font-bold text-white mt-1">
            {gapProject.project_blueprint.project_name}
          </h3>
          <p className="text-xs text-neutral-400 mt-0.5">
            {gapProject.project_blueprint.tagline}
          </p>
        </div>
        <div className="text-xs px-2.5 py-1 rounded bg-neutral-800 text-neutral-300 border border-neutral-700">
          Targeting: {gapProject.targeted_gaps.join(", ")}
        </div>
      </div>

      <div>
        <h4 className="text-xs font-semibold text-neutral-300 uppercase tracking-wider mb-1">
          System Design Summary
        </h4>
        <p className="text-xs text-neutral-300 leading-relaxed">
          {gapProject.project_blueprint.architecture_summary}
        </p>
      </div>

      <div>
        <h4 className="text-xs font-semibold text-neutral-300 uppercase tracking-wider mb-2">
          Phased Milestones
        </h4>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {gapProject.project_blueprint.milestones.map((m, i) => (
            <div key={i} className="p-3 rounded-lg bg-neutral-950 border border-neutral-850">
              <span className="text-xs font-bold text-neutral-200">{m.phase}</span>
              <ul className="mt-2 space-y-1">
                {m.deliverables.map((d, di) => (
                  <li key={di} className="text-xs text-neutral-400 flex items-start gap-1.5">
                    <span className="text-indigo-400">&bull;</span> {d}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>

      <div>
        <h4 className="text-xs font-semibold text-neutral-300 uppercase tracking-wider mb-2">
          Resume Impact Bullets (Add Once Built)
        </h4>
        <ul className="space-y-1.5">
          {gapProject.project_blueprint.resume_bullet_points.map((b, i) => (
            <li
              key={i}
              className="text-xs text-white bg-neutral-950 p-2.5 rounded-lg border border-neutral-850"
            >
              &bull; {b}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

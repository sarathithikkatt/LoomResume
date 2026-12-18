"use client";

import { Palette } from "lucide-react";

const RESUME_TEMPLATES = [
  { id: "modern", name: "Modern Clean", desc: "Crisp sans-serif, standard ATS format" },
  { id: "classic", name: "Classic Ivy", desc: "Serif typography, Harvard executive styling" },
  { id: "minimal", name: "Tech Minimalist", desc: "High density 1-page layout with mono accents" },
  { id: "executive", name: "Executive Accent", desc: "Deep navy bands and leadership headers" },
];

interface TemplateSwitcherProps {
  selectedTemplate: string;
  switchingTemplate: boolean;
  onSelectTemplate: (templateId: string) => void;
}

export function TemplateSwitcher({
  selectedTemplate,
  switchingTemplate,
  onSelectTemplate,
}: TemplateSwitcherProps) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-xl bg-neutral-900 border border-neutral-800">
      <div className="flex items-center gap-2">
        <Palette className="h-4 w-4 text-indigo-400" />
        <span className="text-xs font-semibold text-neutral-300">Style Template:</span>
        {switchingTemplate && (
          <span className="text-[11px] text-indigo-400 animate-pulse">Switching styles...</span>
        )}
      </div>
      <div className="grid grid-cols-2 sm:flex sm:flex-wrap gap-2">
        {RESUME_TEMPLATES.map((t) => (
          <button
            key={t.id}
            onClick={() => onSelectTemplate(t.id)}
            disabled={switchingTemplate}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition text-left sm:text-center ${
              selectedTemplate === t.id
                ? "bg-indigo-600 text-white shadow-md shadow-indigo-600/30"
                : "bg-neutral-800 text-neutral-400 hover:text-neutral-200 hover:bg-neutral-700"
            }`}
          >
            {t.name}
          </button>
        ))}
      </div>
    </div>
  );
}

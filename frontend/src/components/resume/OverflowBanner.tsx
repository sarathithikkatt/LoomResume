"use client";

import { AlertCircle } from "lucide-react";

interface OverflowBannerProps {
  pageCount: number | null | undefined;
  isOverflowing?: boolean;
  switchingTemplate: boolean;
  onAutoFit: () => void;
}

export function OverflowBanner({
  pageCount,
  isOverflowing,
  switchingTemplate,
  onAutoFit,
}: OverflowBannerProps) {
  const overflowing = Boolean(isOverflowing || (pageCount !== null && pageCount !== undefined && pageCount > 1));
  if (!overflowing) return null;

  return (
    <div
      role="alert"
      className="p-3.5 rounded-xl bg-amber-950/60 border border-amber-700/50 flex items-center justify-between gap-4"
    >
      <div className="flex items-center gap-2 text-xs text-amber-200">
        <AlertCircle className="h-4 w-4 text-amber-400 shrink-0" />
        <span>
          Page overflow detected: resume renders across{" "}
          <strong>{pageCount ?? "multiple"} pages</strong>. Auto-fit can tighten margins and trim
          lowest-scoring bullets to fit 1 page.
        </span>
      </div>
      <button
        onClick={onAutoFit}
        disabled={switchingTemplate}
        className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold shrink-0 transition disabled:opacity-50"
      >
        Auto-Fit to 1 Page
      </button>
    </div>
  );
}

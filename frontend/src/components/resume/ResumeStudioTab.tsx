"use client";

import { Download, FileText } from "lucide-react";
import { api } from "@/lib/api";
import type { ResumeData } from "@/lib/types";
import { OverflowBanner } from "./OverflowBanner";
import { TemplateSwitcher } from "./TemplateSwitcher";

interface ResumeStudioTabProps {
  currentResume: ResumeData | null;
  selectedTemplate: string;
  switchingTemplate: boolean;
  onSwitchTemplate: (templateId: string, autoFit?: boolean) => Promise<void>;
}

export function ResumeStudioTab({
  currentResume,
  selectedTemplate,
  switchingTemplate,
  onSwitchTemplate,
}: ResumeStudioTabProps) {
  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Resume Studio</h2>
          <p className="text-sm text-neutral-400">
            Live compiled resume customized for your target JD and lens.
          </p>
        </div>
        {currentResume && (
          <div className="flex items-center gap-3">
            {currentResume.page_count !== undefined && currentResume.page_count !== null && (
              <span className="text-xs px-2.5 py-1 rounded-md bg-neutral-900 border border-neutral-800 text-neutral-300">
                Pages: <strong>{currentResume.page_count}</strong>
              </span>
            )}
            <a
              href={api.getResumePdfUrl(currentResume.resume_id)}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-lg shadow-indigo-600/20 transition"
            >
              <Download className="h-4 w-4" />
              Download PDF
            </a>
          </div>
        )}
      </div>

      <TemplateSwitcher
        selectedTemplate={selectedTemplate}
        switchingTemplate={switchingTemplate}
        onSelectTemplate={(templateId) => onSwitchTemplate(templateId, false)}
      />

      {currentResume && (
        <OverflowBanner
          pageCount={currentResume.page_count}
          isOverflowing={currentResume.is_overflowing}
          switchingTemplate={switchingTemplate}
          onAutoFit={() => onSwitchTemplate(selectedTemplate, true)}
        />
      )}

      {currentResume ? (
        <div className="bg-white rounded-xl shadow-2xl p-8 border border-neutral-200 overflow-hidden text-neutral-900">
          <div
            dangerouslySetInnerHTML={{ __html: currentResume.final_content }}
            className="resume-preview"
          />
        </div>
      ) : (
        <div className="p-16 text-center rounded-xl bg-neutral-900 border border-neutral-800 text-neutral-500 space-y-3">
          <FileText className="h-10 w-10 mx-auto text-neutral-600" />
          <p className="text-sm">No resume generated yet.</p>
          <p className="text-xs text-neutral-600">
            Go to the <strong>JD Match &amp; Refract</strong> tab, analyze a JD, and click
            &quot;Generate Tailored Resume&quot;.
          </p>
        </div>
      )}
    </div>
  );
}

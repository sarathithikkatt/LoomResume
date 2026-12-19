"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  RefreshCw,
  ShieldCheck,
  Wand2,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  DeterministicCheckItem,
  ExpertReview,
  IndustryField,
  ResumeData,
} from "@/lib/types";

const FALLBACK_FIELDS: IndustryField[] = [
  {
    id: "software_engineering",
    name: "Software / Systems Engineering",
    short_name: "Software Eng",
    version: "1.0",
    description: "Impact-first technical resumes",
    preferred_templates: ["modern", "minimal"],
    recommended_template: "modern",
    standards: [],
    required_sections: ["experience", "skills"],
    page_rules: { default_max_pages: 1 },
  },
  {
    id: "finance",
    name: "Finance / Investment Banking / Consulting",
    short_name: "Finance / IB",
    version: "1.0",
    description: "Strict 1-page serif executive layout",
    preferred_templates: ["classic"],
    recommended_template: "classic",
    standards: [],
    required_sections: ["education", "experience"],
    page_rules: { default_max_pages: 1 },
  },
  {
    id: "product_management",
    name: "Product Management",
    short_name: "Product Mgmt",
    version: "1.0",
    description: "Outcome-over-output product narratives",
    preferred_templates: ["modern", "executive"],
    recommended_template: "modern",
    standards: [],
    required_sections: ["experience"],
    page_rules: { default_max_pages: 1 },
  },
  {
    id: "data_science",
    name: "Data Science & Machine Learning",
    short_name: "Data / ML",
    version: "1.0",
    description: "Model rigor and production impact",
    preferred_templates: ["minimal", "modern"],
    recommended_template: "minimal",
    standards: [],
    required_sections: ["experience", "skills"],
    page_rules: { default_max_pages: 1 },
  },
  {
    id: "sales_growth",
    name: "Sales / Growth / Marketing",
    short_name: "Sales & Growth",
    version: "1.0",
    description: "Quota attainment and pipeline metrics",
    preferred_templates: ["modern", "executive"],
    recommended_template: "executive",
    standards: [],
    required_sections: ["experience"],
    page_rules: { default_max_pages: 1 },
  },
  {
    id: "healthcare",
    name: "Healthcare / Clinical / Biotech",
    short_name: "Healthcare",
    version: "1.0",
    description: "Licensure, compliance, and clinical CV depth",
    preferred_templates: ["classic"],
    recommended_template: "classic",
    standards: [],
    required_sections: ["education", "experience"],
    page_rules: { default_max_pages: 3 },
  },
  {
    id: "design",
    name: "Product Design / UX",
    short_name: "Design / UX",
    version: "1.0",
    description: "Portfolio-anchored UX impact framing",
    preferred_templates: ["modern"],
    recommended_template: "modern",
    standards: [],
    required_sections: ["experience", "skills"],
    page_rules: { default_max_pages: 1 },
  },
  {
    id: "academia",
    name: "Academia / Research",
    short_name: "Academia / CV",
    version: "1.0",
    description: "Multi-page CV, publications, and grants",
    preferred_templates: ["classic"],
    recommended_template: "classic",
    standards: [],
    required_sections: ["education", "experience"],
    page_rules: { default_max_pages: 5 },
  },
];

interface IndustryExpertPanelProps {
  currentResume: ResumeData;
  selectedTemplate: string;
  switchingTemplate: boolean;
  userId?: string;
  jdSessionId?: string;
  onSwitchTemplate: (templateId: string, autoFit?: boolean) => Promise<void>;
  onApplyRewrite?: (nodeId: string, rewrittenText: string) => Promise<void>;
  onToast?: (message: string) => void;
}

export function IndustryExpertPanel({
  currentResume,
  selectedTemplate,
  switchingTemplate,
  userId,
  jdSessionId,
  onSwitchTemplate,
  onApplyRewrite,
  onToast,
}: IndustryExpertPanelProps) {
  const [fields, setFields] = useState<IndustryField[]>(FALLBACK_FIELDS);
  const [industry, setIndustry] = useState<string>("auto");
  const [seniority, setSeniority] = useState<string>("senior");
  const [auditing, setAuditing] = useState(false);
  const [stageLabel, setStageLabel] = useState<string | null>(null);
  const [stage1Checks, setStage1Checks] = useState<DeterministicCheckItem[]>([]);
  const [review, setReview] = useState<ExpertReview | null>(null);
  const [appliedNodeIds, setAppliedNodeIds] = useState<Record<string, boolean>>({});
  const [applyingNodeId, setApplyingNodeId] = useState<string | null>(null);

  useEffect(() => {
    if (typeof api.getExpertFields !== "function") return;
    api
      .getExpertFields()
      .then((res) => {
        if (Array.isArray(res.fields) && res.fields.length > 0) {
          setFields(res.fields);
        }
      })
      .catch(() => {
        // Keep built-in fallback list when offline
      });
  }, []);

  async function handleRunAudit() {
    setAuditing(true);
    setStageLabel("Running deterministic checks...");
    setReview(null);
    setStage1Checks([]);
    setAppliedNodeIds({});

    const payload = {
      resume_id: currentResume.resume_id,
      industry,
      seniority_level: seniority,
      jd_session_id: jdSessionId || currentResume.jd_session_id,
      user_id: userId || currentResume.user_id,
    };

    try {
      if (typeof api.streamReviewResume === "function") {
        await api.streamReviewResume(payload, (evt) => {
          if (evt.type === "stage1_complete" && Array.isArray(evt.deterministic_checks)) {
            setStage1Checks(evt.deterministic_checks as DeterministicCheckItem[]);
            setStageLabel("Auditing domain alignment via LLM...");
          } else if (evt.type === "complete") {
            const fullReview = evt as unknown as ExpertReview;
            setReview(fullReview);
            if (Array.isArray(fullReview.deterministic_checks)) {
              setStage1Checks(fullReview.deterministic_checks);
            }
            setStageLabel(null);
          } else if (evt.type === "error" && typeof evt.error === "string") {
            throw new Error(evt.error);
          }
        });
      } else if (typeof api.reviewResume === "function") {
        const res = await api.reviewResume(payload);
        setReview(res);
        setStage1Checks(res.deterministic_checks || []);
        setStageLabel(null);
      }
    } catch (err: unknown) {
      setStageLabel(null);
      onToast?.("Industry audit error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setAuditing(false);
    }
  }

  async function handleApplySuggestion(nodeId: string, rewritten: string) {
    if (!onApplyRewrite) return;
    setApplyingNodeId(nodeId);
    try {
      await onApplyRewrite(nodeId, rewritten);
      setAppliedNodeIds((prev) => ({ ...prev, [nodeId]: true }));
    } catch (err: unknown) {
      onToast?.("Failed to apply rewrite: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setApplyingNodeId(null);
    }
  }

  const activeChecks = review?.deterministic_checks || stage1Checks;

  return (
    <aside className="rounded-xl bg-neutral-900 border border-neutral-800 p-5 space-y-5 h-fit">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <Award className="h-4 w-4 text-indigo-400 shrink-0" />
          <div>
            <h3 className="text-sm font-bold text-white">Industry Expert Auditor</h3>
            <p className="text-[11px] text-neutral-400">
              Deterministic rules + DiffService-guarded domain audit
            </p>
          </div>
        </div>
        {review && (
          <div className="text-right">
            <div className="text-xl font-extrabold text-indigo-400 leading-none">
              {review.industry_score}
              <span className="text-xs text-neutral-500 font-normal">/100</span>
            </div>
            <div className="text-[10px] text-neutral-500 mt-0.5">{review.industry_name}</div>
          </div>
        )}
      </div>

      {/* Field & Seniority Controls */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        <div>
          <label
            htmlFor="expert-industry-select"
            className="block text-[10px] font-semibold uppercase tracking-wider text-neutral-400 mb-1"
          >
            Industry Field
          </label>
          <select
            id="expert-industry-select"
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            className="w-full rounded-lg bg-neutral-950 border border-neutral-800 px-2.5 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
          >
            <option value="auto">Auto-Detect (from JD / Profile)</option>
            {fields.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="expert-seniority-select"
            className="block text-[10px] font-semibold uppercase tracking-wider text-neutral-400 mb-1"
          >
            Seniority Level
          </label>
          <select
            id="expert-seniority-select"
            value={seniority}
            onChange={(e) => setSeniority(e.target.value)}
            className="w-full rounded-lg bg-neutral-950 border border-neutral-800 px-2.5 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
          >
            <option value="junior">Junior / Entry</option>
            <option value="mid">Mid-Level</option>
            <option value="senior">Senior</option>
            <option value="staff">Staff / Principal</option>
            <option value="executive">Executive / Director</option>
          </select>
        </div>
      </div>

      <button
        type="button"
        onClick={handleRunAudit}
        disabled={auditing}
        className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-lg shadow-indigo-600/20 transition disabled:opacity-50"
      >
        {auditing ? (
          <>
            <RefreshCw className="h-3.5 w-3.5 animate-spin" />
            {stageLabel || "Auditing Resume..."}
          </>
        ) : (
          <>
            <ShieldCheck className="h-3.5 w-3.5" />
            Run Industry Audit
          </>
        )}
      </button>

      {/* Sub-Scores */}
      {review && (
        <div className="space-y-3 pt-1">
          <p className="text-xs text-neutral-300 leading-relaxed bg-neutral-950 border border-neutral-800 rounded-lg p-3">
            {review.summary}
          </p>
          <div className="grid grid-cols-2 gap-2 text-[11px]">
            {[
              { label: "Standards", val: review.sub_scores.formatting_and_standards },
              { label: "Quantification", val: review.sub_scores.impact_quantification },
              { label: "Domain Vocab", val: review.sub_scores.domain_vocabulary },
              { label: "Seniority Fit", val: review.sub_scores.seniority_calibration },
            ].map((item) => (
              <div
                key={item.label}
                className="p-2.5 rounded-lg bg-neutral-950 border border-neutral-800 flex items-center justify-between"
              >
                <span className="text-neutral-400">{item.label}</span>
                <span className="font-bold text-white">{item.val}%</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Stage 1 Deterministic Checks */}
      {activeChecks.length > 0 && (
        <div className="space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
            Stage 1 Standards Checks
          </div>
          <div className="space-y-2">
            {activeChecks.map((chk) => (
              <div
                key={chk.id}
                className={`p-2.5 rounded-lg border text-xs flex items-start gap-2.5 ${
                  chk.passed
                    ? "bg-emerald-950/20 border-emerald-900/50 text-emerald-200"
                    : chk.severity === "critical"
                      ? "bg-rose-950/30 border-rose-800/60 text-rose-200"
                      : "bg-amber-950/30 border-amber-800/50 text-amber-200"
                }`}
              >
                {chk.passed ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
                ) : (
                  <XCircle className="h-3.5 w-3.5 text-rose-400 shrink-0 mt-0.5" />
                )}
                <div className="flex-1 space-y-1">
                  <div className="font-semibold">{chk.label}</div>
                  <div className="text-[11px] opacity-90">{chk.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Recommended 1-Click Actions (Template Switch / Auto-Fit) */}
      {review &&
        review.recommended_actions.some(
          (a) => a.action_type === "switch_template" || a.action_type === "auto_fit"
        ) && (
          <div className="space-y-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
              Quick Fixes
            </div>
            <div className="flex flex-wrap gap-2">
              {review.recommended_actions
                .filter(
                  (a) => a.action_type === "switch_template" || a.action_type === "auto_fit"
                )
                .map((action, idx) => (
                  <button
                    key={idx}
                    type="button"
                    disabled={switchingTemplate}
                    onClick={() => {
                      if (action.action_type === "switch_template" && action.template) {
                        onSwitchTemplate(action.template, false);
                      } else if (action.action_type === "auto_fit") {
                        onSwitchTemplate(selectedTemplate, true);
                      }
                    }}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-200 text-[11px] font-semibold transition disabled:opacity-50"
                  >
                    <Wand2 className="h-3 w-3" />
                    {action.label}
                  </button>
                ))}
            </div>
          </div>
        )}

      {/* Critical Issues */}
      {review && review.critical_issues.length > 0 && (
        <div className="space-y-2">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-400 flex items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5" />
            Critical Recruiter Red Flags
          </div>
          <ul className="space-y-1.5 text-xs text-rose-200/90 list-disc list-inside bg-rose-950/20 border border-rose-900/40 rounded-lg p-3">
            {review.critical_issues.map((issue, idx) => (
              <li key={idx}>{issue}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Verified Bullet Rewrites */}
      {review && review.line_suggestions.length > 0 && (
        <div className="space-y-2.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-indigo-300">
            Verified Bullet Improvements ({review.line_suggestions.length})
          </div>
          <div className="space-y-3">
            {review.line_suggestions.map((sug) => {
              const isApplied = Boolean(appliedNodeIds[sug.node_id]);
              const isApplying = applyingNodeId === sug.node_id;
              return (
                <div
                  key={sug.node_id}
                  className="p-3 rounded-lg bg-neutral-950 border border-neutral-800 space-y-2 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-neutral-300">
                      {sug.company} &mdash; <span className="text-neutral-500">{sug.role}</span>
                    </span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-950/60 text-emerald-300 border border-emerald-800/50">
                      Diff Verified
                    </span>
                  </div>
                  <div className="text-[11px] text-neutral-500 line-through">
                    {sug.original_bullet}
                  </div>
                  <div className="text-xs text-neutral-100 font-medium leading-relaxed">
                    {sug.suggested_rewrite}
                  </div>
                  <div className="text-[11px] text-neutral-400">{sug.rationale}</div>
                  {onApplyRewrite && (
                    <button
                      type="button"
                      disabled={isApplied || isApplying}
                      onClick={() => handleApplySuggestion(sug.node_id, sug.suggested_rewrite)}
                      className="mt-1 flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-indigo-600/20 hover:bg-indigo-600/35 border border-indigo-500/40 text-indigo-300 text-[11px] font-semibold transition disabled:opacity-50"
                    >
                      <Wand2 className="h-3 w-3" />
                      {isApplied
                        ? "Applied to Vault & Resume"
                        : isApplying
                          ? "Applying..."
                          : "Apply Suggested Rewrite"}
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </aside>
  );
}

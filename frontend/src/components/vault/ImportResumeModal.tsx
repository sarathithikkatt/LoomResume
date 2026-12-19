"use client";

import { ChangeEvent, useState } from "react";
import { AlertCircle, CheckCircle, FileUp, RefreshCw, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { ParsedProfileDraft } from "@/lib/types";

const MAX_BYTES = 5 * 1024 * 1024;

interface ImportResumeModalProps {
  isOpen: boolean;
  onClose: () => void;
  onImported: () => Promise<void>;
}

export function ImportResumeModal({ isOpen, onClose, onImported }: ImportResumeModalProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [parsing, setParsing] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<ParsedProfileDraft | null>(null);

  if (!isOpen) return null;

  function validateFile(file: File): string | null {
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".pdf") && !lower.endsWith(".docx")) {
      return "Unsupported file format. Please select a PDF (.pdf) or DOCX (.docx) file.";
    }
    if (file.size > MAX_BYTES) {
      return "File exceeds the 5MB upload limit.";
    }
    return null;
  }

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0] || null;
    setError(null);
    setDraft(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const validationErr = validateFile(file);
    if (validationErr) {
      setError(validationErr);
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  }

  async function handleParse() {
    if (!selectedFile) return;
    const validationErr = validateFile(selectedFile);
    if (validationErr) {
      setError(validationErr);
      return;
    }
    setParsing(true);
    setError(null);
    try {
      const parsed = await api.parseResume(selectedFile);
      setDraft(parsed);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setParsing(false);
    }
  }

  function handleUpdateBulletText(expIdx: number, bulletIdx: number, newText: string) {
    if (!draft) return;
    const nextExp = draft.experience.map((exp, ei) => {
      if (ei !== expIdx) return exp;
      return {
        ...exp,
        bullets: exp.bullets.map((b, bi) => (bi === bulletIdx ? { ...b, text: newText } : b)),
      };
    });
    setDraft({ ...draft, experience: nextExp });
  }

  function handleDeleteBullet(expIdx: number, bulletIdx: number) {
    if (!draft) return;
    const nextExp = draft.experience.map((exp, ei) => {
      if (ei !== expIdx) return exp;
      return {
        ...exp,
        bullets: exp.bullets.filter((_, bi) => bi !== bulletIdx),
      };
    });
    setDraft({ ...draft, experience: nextExp });
  }

  async function handleCommit() {
    if (!draft) return;
    setCommitting(true);
    setError(null);
    try {
      await api.commitProfile(draft);
      await onImported();
      setDraft(null);
      setSelectedFile(null);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setCommitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      <div className="w-full max-w-3xl max-h-[90vh] flex flex-col rounded-2xl bg-neutral-900 border border-neutral-800 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-800">
          <div>
            <h3 className="text-sm font-bold text-white">Import Resume to Experience Vault</h3>
            <p className="text-xs text-neutral-400">
              Upload a PDF or DOCX resume (max 5MB), review extracted bullets, and populate your vault.
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close import modal"
            className="text-neutral-400 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {/* File Upload Controls */}
          <div className="p-4 rounded-xl bg-neutral-950 border border-dashed border-neutral-700 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <FileUp className="h-5 w-5 text-indigo-400 shrink-0" />
              <div>
                <label htmlFor="resume-file-input" className="text-xs font-medium text-neutral-200 block">
                  Select Resume File (.pdf or .docx)
                </label>
                <input
                  id="resume-file-input"
                  type="file"
                  accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                  onChange={handleFileChange}
                  className="mt-1 text-xs text-neutral-400 file:mr-3 file:py-1 file:px-3 file:rounded-md file:border-0 file:text-xs file:font-semibold file:bg-neutral-800 file:text-neutral-200 hover:file:bg-neutral-700"
                />
              </div>
            </div>
            <button
              onClick={handleParse}
              disabled={!selectedFile || parsing}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition disabled:opacity-50 shrink-0"
            >
              {parsing ? (
                <>
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                  Extracting Draft...
                </>
              ) : (
                "Parse Resume Draft"
              )}
            </button>
          </div>

          {error && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-rose-950/60 border border-rose-800/60 text-rose-300 text-xs flex items-center gap-2"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Extracted Draft Review */}
          {draft && (
            <div className="space-y-5">
              <div className="p-3 rounded-lg bg-emerald-950/40 border border-emerald-800/50 text-emerald-300 text-xs flex items-center gap-2">
                <CheckCircle className="h-4 w-4 shrink-0" />
                <span>
                  Review and edit extracted details below before saving to your Experience Vault.
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block text-neutral-400 mb-1 text-[10px] uppercase font-semibold">
                    Candidate Name
                  </label>
                  <input
                    type="text"
                    value={draft.personal_info.name}
                    onChange={(e) =>
                      setDraft({
                        ...draft,
                        personal_info: { ...draft.personal_info, name: e.target.value },
                      })
                    }
                    className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white"
                  />
                </div>
                <div>
                  <label className="block text-neutral-400 mb-1 text-[10px] uppercase font-semibold">
                    Email
                  </label>
                  <input
                    type="email"
                    value={draft.personal_info.email}
                    onChange={(e) =>
                      setDraft({
                        ...draft,
                        personal_info: { ...draft.personal_info, email: e.target.value },
                      })
                    }
                    className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white"
                  />
                </div>
              </div>

              <div className="text-xs">
                <label className="block text-neutral-400 mb-1 text-[10px] uppercase font-semibold">
                  Master Summary
                </label>
                <textarea
                  rows={2}
                  value={draft.summary}
                  onChange={(e) => setDraft({ ...draft, summary: e.target.value })}
                  className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white"
                />
              </div>

              {draft.education && !Array.isArray(draft.education) && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs p-3 rounded-xl bg-neutral-950 border border-neutral-800">
                  <div>
                    <label className="block text-neutral-400 mb-1 text-[10px] uppercase font-semibold">
                      Education Degree
                    </label>
                    <input
                      type="text"
                      value={draft.education.degree || ""}
                      onChange={(e) =>
                        setDraft({
                          ...draft,
                          education: {
                            ...(Array.isArray(draft.education) ? {} : draft.education),
                            degree: e.target.value,
                          },
                        })
                      }
                      className="w-full rounded-lg bg-neutral-900 border border-neutral-800 p-2 text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-neutral-400 mb-1 text-[10px] uppercase font-semibold">
                      Institution
                    </label>
                    <input
                      type="text"
                      value={draft.education.institution || ""}
                      onChange={(e) =>
                        setDraft({
                          ...draft,
                          education: {
                            ...(Array.isArray(draft.education) ? {} : draft.education),
                            institution: e.target.value,
                          },
                        })
                      }
                      className="w-full rounded-lg bg-neutral-900 border border-neutral-800 p-2 text-white"
                    />
                  </div>
                </div>
              )}

              <div className="space-y-3">
                <h4 className="text-xs font-semibold text-neutral-300 uppercase tracking-wider">
                  Extracted Experience Bullets ({draft.experience.length} Roles)
                </h4>
                {draft.experience.map((exp, expIdx) => (
                  <div
                    key={expIdx}
                    className="p-4 rounded-xl bg-neutral-950 border border-neutral-800 space-y-2"
                  >
                    <div className="flex items-center justify-between text-xs font-semibold text-white">
                      <span>
                        {exp.company} &mdash; <span className="text-neutral-400">{exp.role}</span>
                      </span>
                      <span className="text-neutral-500 font-mono">{exp.duration}</span>
                    </div>
                    <div className="space-y-2">
                      {exp.bullets.map((bullet, bIdx) => (
                        <div key={bIdx} className="flex items-start gap-2">
                          <textarea
                            rows={2}
                            aria-label={`Bullet ${expIdx + 1}-${bIdx + 1}`}
                            value={bullet.text}
                            onChange={(e) => handleUpdateBulletText(expIdx, bIdx, e.target.value)}
                            className="flex-1 rounded-lg bg-neutral-900 border border-neutral-800 p-2 text-xs text-neutral-200 focus:outline-none focus:border-indigo-500"
                          />
                          <button
                            onClick={() => handleDeleteBullet(expIdx, bIdx)}
                            aria-label={`Remove bullet ${bIdx + 1}`}
                            className="p-2 text-neutral-500 hover:text-rose-400"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 px-6 py-4 border-t border-neutral-800 bg-neutral-900">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg text-xs text-neutral-400 hover:text-white"
          >
            Cancel
          </button>
          <button
            onClick={handleCommit}
            disabled={!draft || committing}
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow transition disabled:opacity-50"
          >
            {committing ? "Populating Vault..." : "Commit to Experience Vault"}
          </button>
        </div>
      </div>
    </div>
  );
}

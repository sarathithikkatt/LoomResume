"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  FileText,
  KeyRound,
  Layers,
  MessageSquare,
  RefreshCw,
  Sparkles,
  Target,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { loadLLMSettings } from "@/lib/llmSettings";
import type {
  ChatMessage,
  GapProject,
  JDAnalysis,
  JDScore,
  LLMSettings,
  MockInterview,
  RefractionResult,
  ResumeData,
  VaultData,
  WorkspaceTab,
} from "@/lib/types";
import { SettingsModal } from "./SettingsModal";
import { AgentsTab } from "./agents/AgentsTab";
import { ChatTab } from "./chat/ChatTab";
import { JDMatchTab } from "./jd/JDMatchTab";
import { ResumeStudioTab } from "./resume/ResumeStudioTab";
import { VaultTab } from "./vault/VaultTab";

const VALID_TABS = new Set<WorkspaceTab>(["vault", "jd", "resume", "gap", "chat"]);

export function WorkspaceShell() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const urlTabParam = searchParams.get("tab") as WorkspaceTab | null;
  const urlTab: WorkspaceTab =
    urlTabParam && VALID_TABS.has(urlTabParam) ? urlTabParam : "vault";

  const [localTab, setLocalTab] = useState<WorkspaceTab | null>(null);
  const activeTab: WorkspaceTab = localTab ?? urlTab;
  const [vault, setVault] = useState<VaultData | null>(null);
  const [loadingVault, setLoadingVault] = useState(true);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [llmSettings, setLlmSettings] = useState<LLMSettings>(() => loadLLMSettings());

  // JD Analysis & Refraction State
  const [jdText, setJdText] = useState("");
  const [analyzingJD, setAnalyzingJD] = useState(false);
  const [jdAnalysis, setJdAnalysis] = useState<JDAnalysis | null>(null);
  const [jdScore, setJdScore] = useState<JDScore | null>(null);
  const [selectedLens, setSelectedLens] = useState("platform");
  const [refractions, setRefractions] = useState<Record<string, RefractionResult>>({});

  // Resume State
  const [generatingResume, setGeneratingResume] = useState(false);
  const [currentResume, setCurrentResume] = useState<ResumeData | null>(null);
  const [selectedTemplate, setSelectedTemplate] = useState("modern");
  const [switchingTemplate, setSwitchingTemplate] = useState(false);

  // Agents & Chat State
  const [gapProject, setGapProject] = useState<GapProject | null>(null);
  const [mockInterview, setMockInterview] = useState<MockInterview | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      sender: "loom",
      text: "Hello! I am Loom, your career intelligence engine. Paste a job description, reframe your experience narratives, or architect gap-filler projects.",
    },
  ]);

  const hydratedSessionRef = useRef<string | null>(null);
  const hydratedResumeRef = useRef<string | null>(null);
  const searchParamsStr = searchParams.toString();
  const workingQueryRef = useRef<string>(searchParamsStr);

  useEffect(() => {
    workingQueryRef.current = searchParamsStr;
  }, [searchParamsStr]);

  const showToast = useCallback((message: string) => {
    setToast(message);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

  const syncUrlParams = useCallback(
    (updates: { tab?: WorkspaceTab; session_id?: string | null; resume_id?: string | null }) => {
      const currentQuery = workingQueryRef.current;
      const params = new URLSearchParams(currentQuery);

      if (updates.tab !== undefined) {
        params.set("tab", updates.tab);
      }
      if (updates.session_id !== undefined) {
        if (updates.session_id) {
          params.set("session_id", updates.session_id);
        } else {
          params.delete("session_id");
        }
      }
      if (updates.resume_id !== undefined) {
        if (updates.resume_id) {
          params.set("resume_id", updates.resume_id);
        } else {
          params.delete("resume_id");
        }
      }

      const nextQuery = params.toString();
      if (nextQuery !== currentQuery) {
        workingQueryRef.current = nextQuery;
        router.replace(nextQuery ? `${pathname}?${nextQuery}` : pathname, { scroll: false });
      }
    },
    [pathname, router]
  );

  // Reset local tab override on browser back/forward navigation
  useEffect(() => {
    const handlePopState = () => setLocalTab(null);
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  function handleSelectTab(tab: WorkspaceTab) {
    setLocalTab(tab);
    syncUrlParams({ tab });
  }

  const loadVault = useCallback(async () => {
    setLoadingVault(true);
    try {
      const data = await api.getVault();
      setVault(data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoadingVault(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getVault()
      .then((data) => {
        if (active) setVault(data);
      })
      .catch((err) => console.error(err))
      .finally(() => {
        if (active) setLoadingVault(false);
      });
    api
      .getHealth()
      .then((h) => {
        if (active) setApiOnline(h.status === "ok");
      })
      .catch(() => {
        if (active) setApiOnline(false);
      });
    return () => {
      active = false;
    };
  }, []);

  // Restore session_id from URL params on mount / navigation
  useEffect(() => {
    const urlSessionId = searchParams.get("session_id");
    if (!urlSessionId || !vault?.user || hydratedSessionRef.current === urlSessionId) {
      return;
    }
    hydratedSessionRef.current = urlSessionId;
    api
      .getJDScore(urlSessionId, vault.user.id)
      .then((score) => {
        setJdScore(score);
        setJdAnalysis((prev) =>
          prev?.session_id === urlSessionId
            ? prev
            : {
                session_id: urlSessionId,
                keywords: [...score.present_keywords, ...score.missing_keywords],
                role_level: "",
                technologies: [],
              }
        );
      })
      .catch(() => {
        setJdAnalysis(null);
        setJdScore(null);
        syncUrlParams({ session_id: null });
        showToast("Saved JD session was not found and has been reset.");
      });
  }, [searchParams, vault, syncUrlParams, showToast]);

  // Restore resume_id from URL params on mount / navigation
  useEffect(() => {
    const urlResumeId = searchParams.get("resume_id");
    if (!urlResumeId || hydratedResumeRef.current === urlResumeId) {
      return;
    }
    hydratedResumeRef.current = urlResumeId;
    api
      .getResume(urlResumeId)
      .then((res) => {
        setCurrentResume(res);
        if (res.template) setSelectedTemplate(res.template);
        if (res.lens) setSelectedLens(res.lens);
      })
      .catch(() => {
        setCurrentResume(null);
        syncUrlParams({ resume_id: null });
        showToast("Saved resume was not found and has been reset.");
      });
  }, [searchParams, syncUrlParams, showToast]);

  async function handleTriggerIngest() {
    try {
      await api.triggerIngest();
      await loadVault();
      showToast("Career vault successfully refreshed from master profile!");
    } catch (err: unknown) {
      showToast("Ingestion error: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  async function handleAnalyzeJD() {
    if (!jdText.trim() || !vault?.user) return;
    setAnalyzingJD(true);
    try {
      const analysis = await api.analyzeJD(jdText, vault.user.email);
      setJdAnalysis(analysis);
      hydratedSessionRef.current = analysis.session_id;
      syncUrlParams({ session_id: analysis.session_id });

      const score = await api.getJDScore(analysis.session_id, vault.user.id);
      setJdScore(score);
    } catch (err: unknown) {
      showToast("JD analysis error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setAnalyzingJD(false);
    }
  }

  async function handleGenerateResume() {
    if (!vault?.user || !jdAnalysis) {
      showToast("Please analyze a job description first.");
      return;
    }
    setGeneratingResume(true);
    try {
      const res = await api.generateResume(
        jdAnalysis.session_id,
        vault.user.id,
        selectedLens,
        selectedTemplate
      );
      setCurrentResume(res);
      hydratedResumeRef.current = res.resume_id;
      setLocalTab("resume");
      syncUrlParams({ tab: "resume", resume_id: res.resume_id });
    } catch (err: unknown) {
      showToast("Resume generation error: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setGeneratingResume(false);
    }
  }

  async function handleSwitchTemplate(templateId: string, autoFit: boolean = false) {
    setSelectedTemplate(templateId);
    if (!currentResume) return;
    setSwitchingTemplate(true);
    try {
      const res = await api.switchResumeTemplate(currentResume.resume_id, templateId, autoFit);
      setCurrentResume((prev) =>
        prev
          ? {
              ...prev,
              template: res.template || templateId,
              final_content: res.final_content,
              page_count: res.page_count,
              is_overflowing: res.is_overflowing,
            }
          : null
      );
    } catch (err: unknown) {
      showToast("Failed to switch template: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setSwitchingTemplate(false);
    }
  }

  async function handleApplyExpertRewrite(nodeId: string, rewrittenText: string) {
    if (!currentResume) return;
    await api.updateNode(nodeId, { raw_text: rewrittenText });
    const res = await api.switchResumeTemplate(currentResume.resume_id, selectedTemplate, false);
    setCurrentResume((prev) =>
      prev
        ? {
            ...prev,
            template: res.template || selectedTemplate,
            final_content: res.final_content,
            page_count: res.page_count,
            is_overflowing: res.is_overflowing,
          }
        : null
    );
    await loadVault();
    showToast("Applied expert rewrite to Vault and refreshed Resume Studio.");
  }

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100 flex flex-col font-sans">
      <header className="border-b border-neutral-800 bg-neutral-900/60 backdrop-blur px-6 py-4 flex items-center justify-between sticky top-0 z-50">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-gradient-to-tr from-indigo-500 to-sky-400 flex items-center justify-center font-bold text-black shadow-lg shadow-indigo-500/20">
            LR
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight text-white flex items-center gap-2">
              LoomResume
              <span className="text-xs px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-400 border border-indigo-500/20">
                v0.1.0 Engine
              </span>
            </h1>
            <p className="text-xs text-neutral-400">The Cross-Functional Impact Engine</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-xs px-3 py-1.5 rounded-md bg-neutral-900 border border-neutral-800">
            <span
              className={`h-2 w-2 rounded-full ${
                apiOnline ? "bg-emerald-500 animate-pulse" : "bg-rose-500"
              }`}
            />
            <span className="text-neutral-400">
              API &amp; DB: {apiOnline ? "Connected" : "Offline"}
            </span>
          </div>

          <button
            onClick={() => setIsSettingsOpen(true)}
            className="flex items-center gap-2 text-xs font-medium px-3 py-1.5 rounded-md bg-neutral-900 hover:bg-neutral-800 border border-neutral-800 text-neutral-200 transition"
          >
            <KeyRound className="h-3.5 w-3.5 text-indigo-400" />
            <span>
              {llmSettings.model
                ? `Model: ${llmSettings.model}`
                : llmSettings.mode === "cloud"
                  ? "Model & Keys (Cloud)"
                  : "Model & Keys"}
            </span>
          </button>

          <button
            onClick={handleTriggerIngest}
            className="flex items-center gap-2 text-xs font-medium px-3 py-1.5 rounded-md bg-neutral-800 hover:bg-neutral-700 text-neutral-200 transition"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Re-sync Vault
          </button>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        <aside className="w-64 border-r border-neutral-800 bg-neutral-900/30 p-4 flex flex-col gap-1 shrink-0">
          <div className="text-xs font-semibold text-neutral-500 px-3 py-2 uppercase tracking-wider">
            Workspace
          </div>

          {(
            [
              { id: "vault", label: "Experience Vault", Icon: Layers },
              { id: "jd", label: "JD Match & Refract", Icon: Target },
              { id: "resume", label: "Resume Studio", Icon: FileText },
              { id: "gap", label: "Gap Projects & Mock", Icon: Sparkles },
              { id: "chat", label: "Loom AI Assistant", Icon: MessageSquare },
            ] as const
          ).map(({ id, label, Icon }) => (
            <button
              key={id}
              onClick={() => handleSelectTab(id)}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                activeTab === id
                  ? "bg-indigo-600/20 text-indigo-300 border border-indigo-500/30"
                  : "text-neutral-400 hover:bg-neutral-800/60 hover:text-neutral-200"
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}

          {vault?.user && (
            <div className="mt-auto pt-4 border-t border-neutral-800/80">
              <div className="p-3 rounded-lg bg-neutral-900 border border-neutral-800 text-xs">
                <div className="font-semibold text-neutral-200">
                  {vault.user.personal_info.name || "Candidate"}
                </div>
                <div className="text-neutral-400 truncate">{vault.user.email}</div>
                <div className="mt-2 text-indigo-400 font-medium">
                  {vault.nodes.length} Nodes &bull; {vault.skills.length} Skills
                </div>
              </div>
            </div>
          )}
        </aside>

        <main className="flex-1 overflow-y-auto p-8">
          {activeTab === "vault" && (
            <VaultTab
              vault={vault}
              loading={loadingVault}
              onRefresh={loadVault}
              onToast={showToast}
            />
          )}

          {activeTab === "jd" && (
            <JDMatchTab
              vault={vault}
              jdText={jdText}
              setJdText={setJdText}
              jdAnalysis={jdAnalysis}
              jdScore={jdScore}
              selectedLens={selectedLens}
              setSelectedLens={setSelectedLens}
              refractions={refractions}
              setRefractions={setRefractions}
              generatingResume={generatingResume}
              onAnalyzeJD={handleAnalyzeJD}
              analyzingJD={analyzingJD}
              onGenerateResume={handleGenerateResume}
              onToast={showToast}
            />
          )}

          {activeTab === "resume" && (
            <ResumeStudioTab
              currentResume={currentResume}
              selectedTemplate={selectedTemplate}
              switchingTemplate={switchingTemplate}
              onSwitchTemplate={handleSwitchTemplate}
              userId={vault?.user?.id}
              jdSessionId={jdAnalysis?.session_id || currentResume?.jd_session_id}
              onApplyRewrite={handleApplyExpertRewrite}
              onToast={showToast}
            />
          )}

          {activeTab === "gap" && (
            <AgentsTab
              vault={vault}
              jdAnalysis={jdAnalysis}
              gapProject={gapProject}
              setGapProject={setGapProject}
              mockInterview={mockInterview}
              setMockInterview={setMockInterview}
              onToast={showToast}
            />
          )}

          {activeTab === "chat" && (
            <ChatTab messages={chatMessages} setMessages={setChatMessages} />
          )}
        </main>
      </div>

      {toast && (
        <div
          role="status"
          className="fixed bottom-5 right-5 z-50 max-w-sm rounded-xl bg-neutral-900 border border-neutral-700 px-4 py-3 text-xs text-neutral-100 shadow-2xl flex items-center gap-3"
        >
          <AlertCircle className="h-4 w-4 text-amber-400 shrink-0" />
          <span className="flex-1">{toast}</span>
          <button
            onClick={() => setToast(null)}
            aria-label="Dismiss notification"
            className="text-neutral-400 hover:text-white"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      <SettingsModal
        key={String(isSettingsOpen)}
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        onSaved={(next) => {
          setLlmSettings(next);
          showToast(
            next.model
              ? `LLM settings saved (${next.model}).`
              : "LLM settings reset to server defaults."
          );
        }}
      />
    </div>
  );
}

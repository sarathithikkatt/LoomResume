/**
 * API client and SSE stream consumers for the LoomResume FastAPI backend.
 */

import { getLLMHeaders } from "./llmSettings";
import type {
  CommitProfileResponse,
  EducationEntry,
  ExpertReview,
  GapProject,
  IndustryField,
  JDAnalysis,
  JDScore,
  MockInterview,
  ParsedProfileDraft,
  RefractionResult,
  ResumeData,
  SSEEnvelope,
  VaultData,
  VaultNode,
  VaultProject,
  VaultSkill,
} from "./types";

export * from "./llmSettings";
export * from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export function getAuthHeaders(): Record<string, string> {
  if (typeof window !== "undefined") {
    const stored = window.localStorage.getItem("loom_auth_token");
    if (stored) {
      return { Authorization: `Bearer ${stored}` };
    }
  }
  const envToken = process.env.NEXT_PUBLIC_API_TOKEN;
  if (envToken) {
    return { Authorization: `Bearer ${envToken}` };
  }
  return {};
}

async function parseErrorDetail(res: Response, fallback: string): Promise<string> {
  const err = await res.json().catch(() => ({ detail: fallback }));
  return typeof err?.detail === "string" ? err.detail : fallback;
}

export async function consumeSSEStream(
  path: string,
  payload: Record<string, unknown>,
  onEvent: (event: SSEEnvelope) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...getAuthHeaders(),
      ...getLLMHeaders(),
    },
    body: JSON.stringify(payload),
    signal,
  });
  if (!res.ok) {
    throw new Error(await parseErrorDetail(res, `Stream request failed (${res.status})`));
  }
  if (!res.body) {
    throw new Error("Streaming response body unavailable");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const lines = frame.split("\n");
      let eventType = "message";
      const dataLines: string[] = [];
      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join("\n")) as SSEEnvelope;
          onEvent({ ...parsed, type: parsed.type || eventType });
        } catch {
          // Ignore malformed frames
        }
      }
    }
  }
}

export const api = {
  async getHealth(): Promise<{ status: string; database: string }> {
    const res = await fetch(`${API_BASE}/health/`);
    return res.json();
  },

  async getVault(): Promise<VaultData> {
    const res = await fetch(`${API_BASE}/ingest/vault`, {
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) throw new Error("Failed to fetch vault data");
    return res.json();
  },

  async triggerIngest(): Promise<Record<string, unknown>> {
    const res = await fetch(`${API_BASE}/ingest/`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify({}),
    });
    if (!res.ok) throw new Error("Ingestion failed");
    return res.json();
  },

  async parseResume(file: File): Promise<ParsedProfileDraft> {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`${API_BASE}/ingest/parse-resume`, {
      method: "POST",
      headers: { ...getAuthHeaders(), ...getLLMHeaders() },
      body: formData,
    });
    if (!res.ok) {
      throw new Error(await parseErrorDetail(res, "Failed to parse resume"));
    }
    return res.json();
  },

  async commitProfile(draft: ParsedProfileDraft): Promise<CommitProfileResponse> {
    const res = await fetch(`${API_BASE}/ingest/commit-profile`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(draft),
    });
    if (!res.ok) {
      throw new Error(await parseErrorDetail(res, "Failed to commit profile"));
    }
    return res.json();
  },

  async analyzeJD(jdText: string, userEmail: string): Promise<JDAnalysis> {
    const res = await fetch(`${API_BASE}/jd/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders(), ...getLLMHeaders() },
      body: JSON.stringify({ jd_text: jdText, user_email: userEmail }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorDetail(res, "JD Analysis failed"));
    }
    return res.json();
  },

  async getJDScore(sessionId: string, userId: string): Promise<JDScore> {
    const res = await fetch(`${API_BASE}/jd/${sessionId}/score?user_id=${userId}`, {
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) {
      const err = new Error(await parseErrorDetail(res, "Failed to score JD")) as Error & {
        status?: number;
      };
      err.status = res.status;
      throw err;
    }
    return res.json();
  },

  async refractNode(nodeId: string, lens: string, userId: string): Promise<RefractionResult> {
    const res = await fetch(`${API_BASE}/refraction/`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders(), ...getLLMHeaders() },
      body: JSON.stringify({ experience_node_id: nodeId, lens, user_id: userId }),
    });
    if (!res.ok) throw new Error("Refraction failed");
    return res.json();
  },

  async generateResume(
    sessionId: string,
    userId: string,
    lens?: string,
    template: string = "modern",
    autoFit: boolean = false
  ): Promise<ResumeData> {
    const res = await fetch(`${API_BASE}/resume/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify({
        jd_session_id: sessionId,
        user_id: userId,
        lens,
        template,
        auto_fit: autoFit,
      }),
    });
    if (!res.ok) throw new Error("Resume generation failed");
    return res.json();
  },

  async getResume(resumeId: string): Promise<ResumeData> {
    const res = await fetch(`${API_BASE}/resume/${resumeId}`, {
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) {
      const err = new Error(await parseErrorDetail(res, "Failed to load resume")) as Error & {
        status?: number;
      };
      err.status = res.status;
      throw err;
    }
    return res.json();
  },

  async switchResumeTemplate(
    resumeId: string,
    template: string,
    autoFit: boolean = false
  ): Promise<ResumeData> {
    const res = await fetch(`${API_BASE}/resume/${resumeId}/template`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify({ template, auto_fit: autoFit }),
    });
    if (!res.ok) throw new Error("Failed to switch resume template");
    return res.json();
  },

  async createNode(data: {
    company: string;
    role: string;
    duration?: string;
    raw_text: string;
    tags?: string[];
  }): Promise<VaultNode> {
    const res = await fetch(`${API_BASE}/ingest/nodes`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Failed to create experience node");
    return res.json();
  },

  async updateNode(
    nodeId: string,
    data: {
      company?: string;
      role?: string;
      duration?: string;
      raw_text?: string;
      tags?: string[];
    }
  ): Promise<VaultNode> {
    const res = await fetch(`${API_BASE}/ingest/nodes/${nodeId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Failed to update experience node");
    return res.json();
  },

  async deleteNode(nodeId: string): Promise<{ status: string; id: string }> {
    const res = await fetch(`${API_BASE}/ingest/nodes/${nodeId}`, {
      method: "DELETE",
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) throw new Error("Failed to delete experience node");
    return res.json();
  },

  async createSkill(data: { skill_name: string; category?: string }): Promise<VaultSkill> {
    const res = await fetch(`${API_BASE}/ingest/skills`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Failed to add skill");
    return res.json();
  },

  async deleteSkill(skillId: string): Promise<{ status: string; id: string }> {
    const res = await fetch(`${API_BASE}/ingest/skills/${skillId}`, {
      method: "DELETE",
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) throw new Error("Failed to delete skill");
    return res.json();
  },

  async createProject(data: {
    name: string;
    description: string;
    tags?: string[];
  }): Promise<VaultProject> {
    const res = await fetch(`${API_BASE}/ingest/projects`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Failed to create project");
    return res.json();
  },

  async updateProject(
    projectId: string,
    data: { name?: string; description?: string; tags?: string[] }
  ): Promise<VaultProject> {
    const res = await fetch(`${API_BASE}/ingest/projects/${projectId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Failed to update project");
    return res.json();
  },

  async deleteProject(projectId: string): Promise<{ status: string; id: string }> {
    const res = await fetch(`${API_BASE}/ingest/projects/${projectId}`, {
      method: "DELETE",
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) throw new Error("Failed to delete project");
    return res.json();
  },

  async updateProfile(data: {
    name?: string;
    label?: string;
    phone?: string;
    location?: string;
    linkedin?: string;
    github?: string;
    portfolio?: string;
    summary?: string;
    education?: EducationEntry | EducationEntry[] | null;
  }): Promise<Record<string, unknown>> {
    const res = await fetch(`${API_BASE}/ingest/profile`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...getAuthHeaders() },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw new Error("Failed to update profile");
    return res.json();
  },

  getResumePdfUrl(resumeId: string): string {
    return `${API_BASE}/resume/${resumeId}/pdf`;
  },

  async architectGapProject(sessionId: string, userId: string): Promise<GapProject> {
    const res = await fetch(`${API_BASE}/agents/gap-project`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders(), ...getLLMHeaders() },
      body: JSON.stringify({ jd_session_id: sessionId, user_id: userId }),
    });
    if (!res.ok) throw new Error("Gap project architecting failed");
    return res.json();
  },

  async generateMockInterview(sessionId: string, userId: string): Promise<MockInterview> {
    const res = await fetch(`${API_BASE}/agents/mock-interview`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders(), ...getLLMHeaders() },
      body: JSON.stringify({ jd_session_id: sessionId, user_id: userId }),
    });
    if (!res.ok) throw new Error("Mock interview generation failed");
    return res.json();
  },

  async chat(message: string): Promise<{ response: string }> {
    const res = await fetch(`${API_BASE}/chat/`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders(), ...getLLMHeaders() },
      body: JSON.stringify({ chat_id: "default-session", message }),
    });
    if (!res.ok) throw new Error("Chat failed");
    return res.json();
  },

  streamRefractForJD(
    sessionId: string,
    payload: { user_id: string; lens?: string; top_k?: number },
    onEvent: (event: SSEEnvelope) => void,
    signal?: AbortSignal
  ): Promise<void> {
    return consumeSSEStream(`/refraction/jd/${sessionId}/stream`, payload, onEvent, signal);
  },

  streamGapProject(
    sessionId: string,
    userId: string,
    onEvent: (event: SSEEnvelope) => void,
    signal?: AbortSignal
  ): Promise<void> {
    return consumeSSEStream(
      "/agents/gap-project/stream",
      { jd_session_id: sessionId, user_id: userId },
      onEvent,
      signal
    );
  },

  streamMockInterview(
    sessionId: string,
    userId: string,
    onEvent: (event: SSEEnvelope) => void,
    signal?: AbortSignal
  ): Promise<void> {
    return consumeSSEStream(
      "/agents/mock-interview/stream",
      { jd_session_id: sessionId, user_id: userId },
      onEvent,
      signal
    );
  },

  streamChat(
    message: string,
    onEvent: (event: SSEEnvelope) => void,
    signal?: AbortSignal
  ): Promise<void> {
    return consumeSSEStream(
      "/chat/stream",
      { chat_id: "default-session", message },
      onEvent,
      signal
    );
  },

  async getExpertFields(): Promise<{ fields: IndustryField[] }> {
    const res = await fetch(`${API_BASE}/experts/fields`, {
      headers: { ...getAuthHeaders() },
    });
    if (!res.ok) throw new Error("Failed to load industry expert fields");
    return res.json();
  },

  async reviewResume(payload: {
    resume_id: string;
    industry?: string;
    seniority_level?: string;
    jd_session_id?: string;
    user_id?: string;
  }): Promise<ExpertReview> {
    const res = await fetch(`${API_BASE}/experts/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...getAuthHeaders(), ...getLLMHeaders() },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(await parseErrorDetail(res, "Industry expert audit failed"));
    }
    return res.json();
  },

  streamReviewResume(
    payload: {
      resume_id: string;
      industry?: string;
      seniority_level?: string;
      jd_session_id?: string;
      user_id?: string;
    },
    onEvent: (event: SSEEnvelope) => void,
    signal?: AbortSignal
  ): Promise<void> {
    return consumeSSEStream("/experts/review/stream", payload, onEvent, signal);
  },
};

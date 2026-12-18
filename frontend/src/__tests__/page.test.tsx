import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Home from "@/app/page";

const replaceMock = vi.fn();
let currentParams = new URLSearchParams("");

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock }),
  usePathname: () => "/",
  useSearchParams: () => currentParams,
}));

const {
  getVaultMock,
  getHealthMock,
  getJDScoreMock,
  getResumeMock,
  analyzeJDMock,
  generateResumeMock,
} = vi.hoisted(() => ({
  getVaultMock: vi.fn(),
  getHealthMock: vi.fn(),
  getJDScoreMock: vi.fn(),
  getResumeMock: vi.fn(),
  analyzeJDMock: vi.fn(),
  generateResumeMock: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getHealth: getHealthMock,
    getVault: getVaultMock,
    getJDScore: getJDScoreMock,
    getResume: getResumeMock,
    analyzeJD: analyzeJDMock,
    generateResume: generateResumeMock,
    triggerIngest: vi.fn(),
    switchResumeTemplate: vi.fn(),
    getResumePdfUrl: (id: string) => `/api/v1/resume/${id}/pdf`,
    refractNode: vi.fn(),
    streamRefractForJD: vi.fn(),
    streamGapProject: vi.fn(),
    streamMockInterview: vi.fn(),
    streamChat: vi.fn(),
    parseResume: vi.fn(),
    commitProfile: vi.fn(),
    createNode: vi.fn(),
    updateNode: vi.fn(),
    deleteNode: vi.fn(),
    createSkill: vi.fn(),
    deleteSkill: vi.fn(),
    createProject: vi.fn(),
    updateProject: vi.fn(),
    deleteProject: vi.fn(),
    updateProfile: vi.fn(),
  },
}));

describe("page.tsx URL-synced workspace state", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    currentParams = new URLSearchParams("");
    getHealthMock.mockResolvedValue({ status: "ok", database: "connected" });
    getVaultMock.mockResolvedValue({
      user: {
        id: "user-1",
        email: "sarath@example.com",
        personal_info: { name: "Sarath I S" },
        summary: "Distributed systems engineer.",
      },
      nodes: [
        {
          id: "node-1",
          company: "One Impression",
          role: "SDE 2",
          duration: "2025 - Present",
          raw_text: "Migrated to ECS reducing latency by 40%.",
          tags: ["ECS", "AWS"],
        },
      ],
      projects: [],
      skills: [{ id: "s1", skill_name: "Go", category: "Languages" }],
    });
  });

  it("syncs active tab to URL query params when switching tabs", async () => {
    render(<Home />);

    await waitFor(() => {
      expect(screen.getByText("The Experience Vault")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /JD Match & Refract/i }));
    expect(replaceMock).toHaveBeenCalledWith("/?tab=jd", { scroll: false });
    expect(screen.getByText("JD Contextualization & Role Refraction")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Loom AI Assistant/i }));
    expect(replaceMock).toHaveBeenCalledWith("/?tab=chat", { scroll: false });
  });

  it("restores tab, session_id, and resume_id from URL params on mount", async () => {
    currentParams = new URLSearchParams("tab=resume&session_id=sess-123&resume_id=res-456");
    getJDScoreMock.mockResolvedValue({
      overall_score: 88,
      semantic_score: 85,
      keyword_score: 92,
      present_keywords: ["Go"],
      missing_keywords: [],
      top_matches: [],
    });
    getResumeMock.mockResolvedValue({
      resume_id: "res-456",
      user_id: "user-1",
      final_content: "<h1>Sarath Resume</h1>",
      page_count: 1,
      is_overflowing: false,
    });

    render(<Home />);

    await waitFor(() => {
      expect(getJDScoreMock).toHaveBeenCalledWith("sess-123", "user-1");
      expect(getResumeMock).toHaveBeenCalledWith("res-456");
    });
    expect(screen.getByRole("heading", { name: "Resume Studio" })).toBeInTheDocument();
    expect(screen.getByText("Sarath Resume")).toBeInTheDocument();
  });

  it("resets stale session_id and resume_id and shows non-blocking toast", async () => {
    currentParams = new URLSearchParams("tab=jd&session_id=deleted-sess&resume_id=deleted-res");
    getJDScoreMock.mockRejectedValue(new Error("Not found"));
    getResumeMock.mockRejectedValue(new Error("Not found"));

    render(<Home />);

    await waitFor(() => {
      expect(replaceMock).toHaveBeenLastCalledWith("/?tab=jd", { scroll: false });
      expect(screen.getByRole("status")).toBeInTheDocument();
    });
  });

  it("analyzes JD and generates resume updating URL session_id and resume_id", async () => {
    analyzeJDMock.mockResolvedValue({
      session_id: "sess-new",
      keywords: ["Kubernetes"],
      role_level: "Senior",
      technologies: ["Go"],
    });
    getJDScoreMock.mockResolvedValue({
      overall_score: 88,
      semantic_score: 85,
      keyword_score: 92,
      present_keywords: ["Go"],
      missing_keywords: ["Kubernetes"],
      top_matches: [],
    });
    generateResumeMock.mockResolvedValue({
      resume_id: "res-new",
      user_id: "user-1",
      final_content: "<h1>Tailored</h1>",
      page_count: 1,
      is_overflowing: false,
    });

    render(<Home />);
    await waitFor(() => expect(screen.getByText("The Experience Vault")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /JD Match & Refract/i }));
    fireEvent.click(screen.getByRole("button", { name: /Load Sample Senior Platform JD/i }));
    fireEvent.click(screen.getByRole("button", { name: /Analyze & Match JD/i }));

    await waitFor(() => {
      expect(analyzeJDMock).toHaveBeenCalled();
      expect(screen.getByText("88%")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Generate Tailored Resume/i }));
    await waitFor(() => {
      expect(generateResumeMock).toHaveBeenCalled();
      expect(screen.getByRole("heading", { name: "Resume Studio" })).toBeInTheDocument();
    });
  });
});

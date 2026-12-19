import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SettingsModal } from "@/components/SettingsModal";
import { ResumeStudioTab } from "@/components/resume/ResumeStudioTab";
import { VaultTab } from "@/components/vault/VaultTab";
import {
  clearLLMSettings,
  getLLMHeaders,
  LLM_SETTINGS_STORAGE_KEY,
} from "@/lib/llmSettings";

const {
  getExpertFieldsMock,
  streamReviewResumeMock,
  updateProfileMock,
} = vi.hoisted(() => ({
  getExpertFieldsMock: vi.fn(),
  streamReviewResumeMock: vi.fn(),
  updateProfileMock: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    getExpertFields: getExpertFieldsMock,
    streamReviewResume: streamReviewResumeMock,
    updateProfile: updateProfileMock,
    getResumePdfUrl: (id: string) => `/api/v1/resume/${id}/pdf`,
  },
}));

describe("SettingsModal and BYOK storage", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    clearLLMSettings();
  });

  it("saves cloud API key to sessionStorage by default and localStorage when opted-in", () => {
    const onSaved = vi.fn();
    const onClose = vi.fn();

    const { unmount } = render(<SettingsModal isOpen={true} onClose={onClose} onSaved={onSaved} />);

    fireEvent.click(screen.getByRole("button", { name: /Cloud API Key/i }));
    fireEvent.change(screen.getByLabelText(/Cloud Provider/i), {
      target: { value: "anthropic" },
    });
    fireEvent.change(screen.getByLabelText(/API Key/i, { selector: "input" }), {
      target: { value: "sk-ant-test-key" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save Settings/i }));

    expect(window.sessionStorage.getItem(LLM_SETTINGS_STORAGE_KEY)).toBeTruthy();
    expect(window.localStorage.getItem(LLM_SETTINGS_STORAGE_KEY)).toBeNull();
    expect(getLLMHeaders()).toEqual({
      "X-LLM-Model": "claude-sonnet-4-20250514",
      "X-LLM-Api-Key": "sk-ant-test-key",
    });

    unmount();

    // Re-open and opt-in to localStorage persistence
    render(<SettingsModal isOpen={true} onClose={onClose} onSaved={onSaved} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: /Save Settings/i }));

    expect(window.localStorage.getItem(LLM_SETTINGS_STORAGE_KEY)).toBeTruthy();
    expect(window.sessionStorage.getItem(LLM_SETTINGS_STORAGE_KEY)).toBeNull();
  });
});

describe("IndustryExpertPanel inside ResumeStudioTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getExpertFieldsMock.mockResolvedValue({
      fields: [
        {
          id: "finance",
          name: "Finance / Investment Banking / Consulting",
          short_name: "Finance / IB",
          version: "1.0",
          description: "Strict 1-page serif layout",
          preferred_templates: ["classic"],
          recommended_template: "classic",
          standards: ["Strict 1-page"],
          required_sections: ["education", "experience"],
          page_rules: { default_max_pages: 1 },
        },
      ],
    });
  });

  it("streams industry audit checks, applies template switch, and applies verified rewrite", async () => {
    const onSwitchTemplate = vi.fn().mockResolvedValue(undefined);
    const onApplyRewrite = vi.fn().mockResolvedValue(undefined);

    streamReviewResumeMock.mockImplementation(async (_payload, onEvent) => {
      onEvent({
        type: "stage1_complete",
        deterministic_checks: [
          {
            id: "template_alignment",
            label: "Template Alignment",
            passed: false,
            severity: "warning",
            detail: "Recommend classic serif template.",
            action_type: "switch_template",
          },
        ],
      });
      onEvent({
        type: "complete",
        resume_id: "res-1",
        industry: "finance",
        industry_name: "Finance / Investment Banking / Consulting",
        detected_industry: "finance",
        seniority_level: "senior",
        industry_score: 84,
        sub_scores: {
          formatting_and_standards: 75,
          impact_quantification: 90,
          domain_vocabulary: 82,
          seniority_calibration: 88,
        },
        summary: "Strong deal quantification; switch to Classic template.",
        deterministic_checks: [
          {
            id: "template_alignment",
            label: "Template Alignment",
            passed: false,
            severity: "warning",
            detail: "Recommend classic serif template.",
            action_type: "switch_template",
          },
        ],
        metrics_summary: { metric_density: 0.8 },
        critical_issues: ["Modern sans-serif layout is non-standard for IB."],
        line_suggestions: [
          {
            node_id: "node-1",
            company: "Lazard",
            role: "Associate",
            original_bullet: "Worked on $500M M&A valuation.",
            suggested_rewrite: "Executed $500M M&A DCF valuation for sell-side mandate.",
            rationale: "Replaces passive opener with transaction action verb.",
            verified: true,
          },
        ],
        recommended_template: "classic",
        recommended_actions: [
          {
            action_type: "switch_template",
            label: "Switch to Classic Template",
            description: "Finance prefers classic serif.",
            template: "classic",
          },
        ],
      });
    });

    render(
      <ResumeStudioTab
        currentResume={{
          resume_id: "res-1",
          user_id: "user-1",
          final_content: "<html><head><style>* { margin: 0; } h1 { color: #111827; }</style></head><body><h1>Resume</h1></body></html>",
          page_count: 1,
          is_overflowing: false,
        }}
        selectedTemplate="modern"
        switchingTemplate={false}
        onSwitchTemplate={onSwitchTemplate}
        onApplyRewrite={onApplyRewrite}
      />
    );

    const styleEl = document.querySelector(".resume-preview style");
    expect(styleEl?.textContent).toContain(".resume-preview h1");
    expect(styleEl?.textContent).not.toContain("* { margin: 0; }");

    fireEvent.click(screen.getByRole("button", { name: /Run Industry Audit/i }));

    await waitFor(() => {
      expect(screen.getByText(/84/)).toBeInTheDocument();
      expect(screen.getByText(/Executed \$500M M&A DCF valuation/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Switch to Classic Template/i }));
    expect(onSwitchTemplate).toHaveBeenCalledWith("classic", false);

    fireEvent.click(screen.getByRole("button", { name: /Apply Suggested Rewrite/i }));
    await waitFor(() => {
      expect(onApplyRewrite).toHaveBeenCalledWith(
        "node-1",
        "Executed $500M M&A DCF valuation for sell-side mandate."
      );
    });
  });
});

describe("VaultTab Education editor", () => {
  it("renders and saves Education updates via api.updateProfile", async () => {
    updateProfileMock.mockResolvedValue({});
    const onRefresh = vi.fn().mockResolvedValue(undefined);

    render(
      <VaultTab
        vault={{
          user: {
            id: "u1",
            email: "a@b.com",
            personal_info: { name: "Sarath" },
            summary: "Bio",
            education: {
              degree: "B.Tech CS",
              institution: "CCE",
              stats: "CGPA: 7.66",
            },
          },
          nodes: [],
          projects: [],
          skills: [],
        }}
        loading={false}
        onRefresh={onRefresh}
        onToast={vi.fn()}
      />
    );

    expect(screen.getByText(/B\.Tech CS/i)).toBeInTheDocument();
    const editButtons = screen.getAllByRole("button", { name: /Edit/i });
    fireEvent.click(editButtons[1]);

    fireEvent.change(screen.getByPlaceholderText(/Degree/i), {
      target: { value: "M.S. Distributed Systems" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save Education/i }));

    await waitFor(() => {
      expect(updateProfileMock).toHaveBeenCalledWith(
        expect.objectContaining({
          education: expect.objectContaining({
            degree: "M.S. Distributed Systems",
            institution: "CCE",
          }),
        })
      );
    });
  });
});

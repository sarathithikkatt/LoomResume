import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AgentsTab } from "@/components/agents/AgentsTab";
import { ChatTab } from "@/components/chat/ChatTab";
import { JDMatchTab } from "@/components/jd/JDMatchTab";
import { VaultTab } from "@/components/vault/VaultTab";

const {
  refractNodeMock,
  streamRefractForJDMock,
  streamGapProjectMock,
  streamMockInterviewMock,
  streamChatMock,
  createNodeMock,
  createSkillMock,
} = vi.hoisted(() => ({
  refractNodeMock: vi.fn(),
  streamRefractForJDMock: vi.fn(),
  streamGapProjectMock: vi.fn(),
  streamMockInterviewMock: vi.fn(),
  streamChatMock: vi.fn(),
  createNodeMock: vi.fn(),
  createSkillMock: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    refractNode: refractNodeMock,
    streamRefractForJD: streamRefractForJDMock,
    streamGapProject: streamGapProjectMock,
    streamMockInterview: streamMockInterviewMock,
    streamChat: streamChatMock,
    createNode: createNodeMock,
    createSkill: createSkillMock,
    updateNode: vi.fn(),
    deleteNode: vi.fn(),
    deleteSkill: vi.fn(),
    createProject: vi.fn(),
    updateProject: vi.fn(),
    deleteProject: vi.fn(),
    updateProfile: vi.fn(),
    parseResume: vi.fn(),
    commitProfile: vi.fn(),
  },
}));

describe("JDMatchTab verification badges and streaming", () => {
  it("renders verification badges for Verified and Fallback refractions and handles batch stream", async () => {
    streamRefractForJDMock.mockImplementation(async (_sid, _payload, onEvent) => {
      onEvent({ type: "node_started", node_id: "n1" });
      onEvent({ type: "progress", node_id: "n1", attempt: 1, status: "generating" });
      onEvent({
        type: "node_complete",
        node_id: "n1",
        result: {
          refraction_id: "r1",
          source_id: "n1",
          lens: "platform",
          original_text: "Original",
          reframed_text: "Reframed",
          used_fallback: false,
          verification: {
            passed: true,
            facts: {
              passed: true,
              preservation_rate: 1.0,
              numeric_preservation: 1.0,
              tech_preservation: 1.0,
              missing_metrics: [],
              missing_techs: [],
            },
            truncation: { is_truncated: false, length_ratio: 1.0 },
            diff: { similarity_ratio: 0.85, additions_count: 1, deletions_count: 1 },
          },
          attempts: 1,
        },
      });
      onEvent({ type: "done" });
    });

    const setRefractions = vi.fn();
    render(
      <JDMatchTab
        vault={{
          user: { id: "u1", email: "a@b.com", personal_info: {} },
          nodes: [
            {
              id: "n1",
              company: "One Impression",
              role: "SDE 2",
              raw_text: "Scaled ECS by 40%.",
              tags: ["ECS"],
            },
          ],
          projects: [],
          skills: [],
        }}
        jdText="Need ECS"
        setJdText={vi.fn()}
        jdAnalysis={{ session_id: "s1", keywords: ["ECS"], role_level: "Senior", technologies: ["ECS"] }}
        jdScore={{
          overall_score: 90,
          semantic_score: 85,
          keyword_score: 98,
          present_keywords: ["ECS"],
          missing_keywords: ["Terraform"],
          top_matches: [
            {
              node_id: "n1",
              company: "One Impression",
              role: "SDE 2",
              raw_text: "Scaled ECS by 40%.",
              similarity: 0.91,
            },
          ],
        }}
        selectedLens="platform"
        setSelectedLens={vi.fn()}
        refractions={{
          n1: {
            refraction_id: null,
            source_id: "n1",
            lens: "platform",
            original_text: "Scaled ECS by 40%.",
            reframed_text: "Scaled ECS by 40%.",
            used_fallback: true,
            fallback_reason: "Kept original text after retries exhausted (fabricated tech: kubernetes)",
            verification: {
              passed: false,
              facts: {
                passed: false,
                preservation_rate: 1,
                numeric_preservation: 1,
                tech_preservation: 1,
                missing_metrics: [],
                missing_techs: [],
              },
              truncation: { is_truncated: false, length_ratio: 1 },
              diff: { similarity_ratio: 1, additions_count: 0, deletions_count: 0 },
            },
            attempts: 3,
          },
        }}
        setRefractions={setRefractions}
        generatingResume={false}
        onAnalyzeJD={vi.fn()}
        analyzingJD={false}
        onGenerateResume={vi.fn()}
        onToast={vi.fn()}
      />
    );

    expect(screen.getByText(/Fallback to Raw Text/i)).toBeInTheDocument();
    expect(screen.getByText(/Metrics: 100%/i)).toBeInTheDocument();
    expect(screen.getByText(/Terraform/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Stream Batch Refract All/i }));
    await waitFor(() => {
      expect(streamRefractForJDMock).toHaveBeenCalled();
      expect(setRefractions).toHaveBeenCalled();
    });
  });
});

describe("AgentsTab and ChatTab streaming", () => {
  it("streams gap project and mock interview in AgentsTab", async () => {
    const setGapProject = vi.fn();
    const setMockInterview = vi.fn();

    streamGapProjectMock.mockImplementation(async (_s, _u, onEvent) => {
      onEvent({ type: "chunk", delta: '{"project_name":' });
      onEvent({
        type: "complete",
        jd_session_id: "s1",
        user_id: "u1",
        targeted_gaps: ["Kafka"],
        project_blueprint: {
          project_name: "Kafka Relay",
          tagline: "Event mesh",
          architecture_summary: "Producer -> Kafka -> Consumer",
          technologies: ["Kafka"],
          milestones: [{ phase: "Phase 1", deliverables: ["Setup"] }],
          metrics_to_measure: ["p99 latency"],
          resume_bullet_points: ["Built Kafka relay."],
        },
      });
    });

    streamMockInterviewMock.mockImplementation(async (_s, _u, onEvent) => {
      onEvent({
        type: "complete",
        jd_session_id: "s1",
        target_skills: ["Kafka"],
        interview_questions: [
          { topic: "Kafka", question: "Explain ISR?", what_to_look_for: "Quorum acks" },
        ],
      });
    });

    render(
      <AgentsTab
        vault={{ user: { id: "u1", email: "a@b.com", personal_info: {} }, nodes: [], projects: [], skills: [] }}
        jdAnalysis={{ session_id: "s1", keywords: ["Kafka"], role_level: "Senior", technologies: [] }}
        gapProject={null}
        setGapProject={setGapProject}
        mockInterview={null}
        setMockInterview={setMockInterview}
        onToast={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Architect Gap-Filler Project/i }));
    await waitFor(() => expect(setGapProject).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: /Generate Mock Interview Questions/i }));
    await waitFor(() => expect(setMockInterview).toHaveBeenCalled());
  });

  it("streams chat chunks in ChatTab", async () => {
    let messages = [{ sender: "loom" as const, text: "Hello!" }];
    const setMessages = vi.fn((updater) => {
      messages = typeof updater === "function" ? updater(messages) : updater;
    });

    streamChatMock.mockImplementation(async (_msg, onEvent) => {
      onEvent({ type: "chunk", delta: "Hi " });
      onEvent({ type: "complete", response: "Hi there!" });
    });

    render(<ChatTab messages={messages} setMessages={setMessages} />);

    const input = screen.getByPlaceholderText(/Ask Loom/i);
    fireEvent.change(input, { target: { value: "Review my ECS bullet" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      expect(streamChatMock).toHaveBeenCalledWith("Review my ECS bullet", expect.any(Function));
    });
  });

  it("opens Add Bullet modal and adds skill in VaultTab", async () => {
    createNodeMock.mockResolvedValue({ id: "n2" });
    createSkillMock.mockResolvedValue({ id: "sk2" });
    const onRefresh = vi.fn().mockResolvedValue(undefined);

    render(
      <VaultTab
        vault={{
          user: { id: "u1", email: "a@b.com", personal_info: { name: "Sarath" }, summary: "Bio" },
          nodes: [],
          projects: [],
          skills: [],
        }}
        loading={false}
        onRefresh={onRefresh}
        onToast={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /^Add Bullet$/i }));
    fireEvent.change(screen.getByPlaceholderText(/Stripe, Uber/i), { target: { value: "Acme" } });
    fireEvent.change(screen.getByPlaceholderText(/Senior Backend Engineer/i), { target: { value: "SDE" } });
    fireEvent.change(screen.getByPlaceholderText(/Architected event streaming/i), { target: { value: "Built API." } });
    fireEvent.click(screen.getByRole("button", { name: /Create Bullet/i }));

    await waitFor(() => expect(createNodeMock).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: /Add Skill/i }));
    fireEvent.change(screen.getByPlaceholderText(/Skill name/i), { target: { value: "Rust" } });
    fireEvent.click(screen.getByRole("button", { name: /^Add$/i }));

    await waitFor(() => expect(createSkillMock).toHaveBeenCalled());
  });
});

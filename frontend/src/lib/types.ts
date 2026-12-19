export type WorkspaceTab = "vault" | "jd" | "resume" | "gap" | "chat";

export interface EducationEntry {
  degree?: string;
  institution?: string;
  duration?: string;
  stats?: string;
  awards?: string[];
}

export interface PersonalInfo {
  name?: string;
  label?: string;
  email?: string;
  phone?: string;
  location?: string;
  linkedin?: string;
  github?: string;
  portfolio?: string;
}

export interface VaultNode {
  id: string;
  company: string;
  role: string;
  duration?: string;
  raw_text: string;
  tags: string[];
}

export interface VaultProject {
  id: string;
  name: string;
  description: string;
  tags: string[];
}

export interface VaultSkill {
  id: string;
  skill_name: string;
  category?: string;
}

export interface VaultData {
  user: {
    id: string;
    email: string;
    personal_info: PersonalInfo;
    summary?: string;
    education?: EducationEntry | EducationEntry[] | null;
  } | null;
  nodes: VaultNode[];
  projects: VaultProject[];
  skills: VaultSkill[];
}

export interface ParsedProfileDraft {
  personal_info: {
    name: string;
    label: string;
    email: string;
    phone: string;
    location: string;
    linkedin: string;
    github: string;
  };
  summary: string;
  experience: Array<{
    company: string;
    role: string;
    duration: string;
    bullets: Array<{
      text: string;
      tags: string[];
    }>;
  }>;
  projects: Array<{
    name: string;
    description: string;
    tags: string[];
  }>;
  skills: Record<string, string[]>;
  education?: EducationEntry | EducationEntry[] | null;
}

export interface CommitProfileResponse {
  status: string;
  user_id: string;
  user_email: string;
  created: {
    experience_nodes: number;
    projects: number;
    skills: number;
  };
  embeddings_enabled: boolean;
}

export interface JDAnalysis {
  session_id: string;
  keywords: string[];
  role_level: string;
  technologies: string[];
}

export interface JDMatchItem {
  node_id: string;
  company: string;
  role: string;
  raw_text: string;
  similarity: number;
}

export interface JDScore {
  overall_score: number;
  semantic_score: number;
  keyword_score: number;
  present_keywords: string[];
  missing_keywords: string[];
  top_matches: JDMatchItem[];
}

export interface RefractionVerificationFacts {
  passed: boolean;
  preservation_rate: number;
  numeric_preservation?: number;
  tech_preservation?: number;
  missing_metrics: string[];
  dropped_metrics?: string[];
  fabricated_metrics?: string[];
  missing_techs: string[];
  dropped_techs?: string[];
  fabricated_tech?: string[];
}

export interface RefractionResult {
  refraction_id: string | null;
  source_id: string;
  lens: string;
  original_text: string;
  reframed_text: string;
  used_fallback?: boolean;
  fallback_reason?: string | null;
  verification: {
    passed: boolean;
    facts: RefractionVerificationFacts;
    truncation: {
      is_truncated: boolean;
      length_ratio: number;
    };
    diff: {
      similarity_ratio: number;
      additions_count: number;
      deletions_count: number;
    };
  };
  attempts: number;
}

export interface ResumeData {
  resume_id: string;
  user_id: string;
  jd_session_id?: string;
  lens?: string;
  template?: string;
  nodes_count?: number;
  projects_count?: number;
  final_content: string;
  page_count?: number | null;
  is_overflowing?: boolean;
  created_at?: string;
}

export interface GapProject {
  jd_session_id: string;
  user_id: string;
  targeted_gaps: string[];
  project_blueprint: {
    project_name: string;
    tagline: string;
    architecture_summary: string;
    technologies: string[];
    milestones: Array<{
      phase: string;
      deliverables: string[];
    }>;
    metrics_to_measure: string[];
    resume_bullet_points: string[];
  };
}

export interface MockInterview {
  jd_session_id: string;
  target_skills: string[];
  interview_questions: Array<{
    topic: string;
    question: string;
    what_to_look_for: string;
  }>;
}

export interface ChatMessage {
  sender: "user" | "loom";
  text: string;
}

export interface SSEEnvelope<T = Record<string, unknown>> {
  type: string;
  [key: string]: unknown;
  result?: T;
}

export type LLMMode = "self_hosted" | "cloud";

export type CloudProvider = "openai" | "anthropic" | "gemini" | "deepseek" | "openrouter";

export interface LLMSettings {
  mode: LLMMode;
  provider: CloudProvider;
  model: string;
  apiKey: string;
  baseUrl: string;
  persistInLocalStorage: boolean;
}

export interface IndustryField {
  id: string;
  name: string;
  short_name: string;
  version: string;
  description: string;
  preferred_templates: string[];
  recommended_template: string;
  standards: string[];
  required_sections: string[];
  page_rules: {
    default_max_pages: number;
    seniority_page_overrides?: Record<string, number>;
  };
}

export interface DeterministicCheckItem {
  id: string;
  label: string;
  passed: boolean;
  severity: "critical" | "warning" | "info" | string;
  detail: string;
  action_type?: string | null;
}

export interface ExpertLineSuggestion {
  node_id: string;
  company: string;
  role: string;
  original_bullet: string;
  suggested_rewrite: string;
  rationale: string;
  verified: boolean;
}

export interface ExpertAction {
  action_type: string;
  label: string;
  description: string;
  template?: string | null;
  node_id?: string | null;
  suggested_rewrite?: string | null;
}

export interface ExpertReview {
  resume_id: string;
  industry: string;
  industry_name: string;
  detected_industry: string;
  seniority_level: string;
  industry_score: number;
  sub_scores: {
    formatting_and_standards: number;
    impact_quantification: number;
    domain_vocabulary: number;
    seniority_calibration: number;
  };
  summary: string;
  deterministic_checks: DeterministicCheckItem[];
  metrics_summary: Record<string, unknown>;
  critical_issues: string[];
  line_suggestions: ExpertLineSuggestion[];
  recommended_template: string;
  recommended_actions: ExpertAction[];
}

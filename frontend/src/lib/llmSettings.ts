import type { LLMSettings } from "./types";

export const LLM_SETTINGS_STORAGE_KEY = "loom_llm_settings";

export const DEFAULT_LLM_SETTINGS: LLMSettings = {
  mode: "self_hosted",
  provider: "openai",
  model: "",
  apiKey: "",
  baseUrl: "",
  persistInLocalStorage: false,
};

export function loadLLMSettings(): LLMSettings {
  if (typeof window === "undefined") {
    return { ...DEFAULT_LLM_SETTINGS };
  }
  try {
    const raw =
      window.sessionStorage?.getItem(LLM_SETTINGS_STORAGE_KEY) ||
      window.localStorage?.getItem(LLM_SETTINGS_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_LLM_SETTINGS };
    const parsed = JSON.parse(raw) as Partial<LLMSettings>;
    return {
      mode: parsed.mode === "cloud" ? "cloud" : "self_hosted",
      provider:
        parsed.provider === "anthropic" ||
        parsed.provider === "gemini" ||
        parsed.provider === "deepseek" ||
        parsed.provider === "openrouter"
          ? parsed.provider
          : "openai",
      model: typeof parsed.model === "string" ? parsed.model : "",
      apiKey: typeof parsed.apiKey === "string" ? parsed.apiKey : "",
      baseUrl: typeof parsed.baseUrl === "string" ? parsed.baseUrl : "",
      persistInLocalStorage: Boolean(parsed.persistInLocalStorage),
    };
  } catch {
    return { ...DEFAULT_LLM_SETTINGS };
  }
}

export function saveLLMSettings(settings: LLMSettings): void {
  if (typeof window === "undefined") return;
  const serialized = JSON.stringify(settings);
  if (settings.persistInLocalStorage) {
    window.localStorage?.setItem(LLM_SETTINGS_STORAGE_KEY, serialized);
    window.sessionStorage?.removeItem(LLM_SETTINGS_STORAGE_KEY);
  } else {
    window.sessionStorage?.setItem(LLM_SETTINGS_STORAGE_KEY, serialized);
    window.localStorage?.removeItem(LLM_SETTINGS_STORAGE_KEY);
  }
}

export function clearLLMSettings(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage?.removeItem(LLM_SETTINGS_STORAGE_KEY);
  window.localStorage?.removeItem(LLM_SETTINGS_STORAGE_KEY);
}

export function getLLMHeaders(): Record<string, string> {
  const s = loadLLMSettings();
  const headers: Record<string, string> = {};
  if (s.model.trim()) {
    headers["X-LLM-Model"] = s.model.trim();
  }
  if (s.apiKey.trim()) {
    headers["X-LLM-Api-Key"] = s.apiKey.trim();
  }
  if (s.baseUrl.trim()) {
    headers["X-LLM-Base-Url"] = s.baseUrl.trim();
  }
  return headers;
}

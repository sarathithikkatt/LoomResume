"use client";

import { useState } from "react";
import { Cloud, Eye, EyeOff, KeyRound, Server, ShieldAlert, X } from "lucide-react";
import {
  clearLLMSettings,
  DEFAULT_LLM_SETTINGS,
  loadLLMSettings,
  saveLLMSettings,
} from "@/lib/llmSettings";
import type { CloudProvider, LLMMode, LLMSettings } from "@/lib/types";

const CLOUD_PROVIDER_OPTIONS: Array<{
  id: CloudProvider;
  label: string;
  defaultModel: string;
  models: string[];
}> = [
  {
    id: "openai",
    label: "OpenAI",
    defaultModel: "gpt-4o",
    models: ["gpt-4o", "gpt-4o-mini", "o3-mini"],
  },
  {
    id: "anthropic",
    label: "Anthropic",
    defaultModel: "claude-sonnet-4-20250514",
    models: ["claude-sonnet-4-20250514", "claude-3-5-haiku-20241022"],
  },
  {
    id: "gemini",
    label: "Google Gemini",
    defaultModel: "gemini/gemini-2.5-flash",
    models: ["gemini/gemini-2.5-flash", "gemini/gemini-2.5-pro"],
  },
  {
    id: "deepseek",
    label: "DeepSeek",
    defaultModel: "deepseek/deepseek-chat",
    models: ["deepseek/deepseek-chat", "deepseek/deepseek-reasoner"],
  },
  {
    id: "openrouter",
    label: "OpenRouter",
    defaultModel: "openrouter/anthropic/claude-sonnet-4",
    models: ["openrouter/anthropic/claude-sonnet-4", "openrouter/openai/gpt-4o"],
  },
];

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSaved: (settings: LLMSettings) => void;
}

export function SettingsModal({ isOpen, onClose, onSaved }: SettingsModalProps) {
  const initial = loadLLMSettings();
  const [mode, setMode] = useState<LLMMode>(initial.mode);
  const [provider, setProvider] = useState<CloudProvider>(initial.provider);
  const [model, setModel] = useState<string>(initial.model);
  const [apiKey, setApiKey] = useState<string>(initial.apiKey);
  const [baseUrl, setBaseUrl] = useState<string>(initial.baseUrl);
  const [persistInLocalStorage, setPersistInLocalStorage] = useState<boolean>(
    initial.persistInLocalStorage
  );
  const [showKey, setShowKey] = useState(false);

  if (!isOpen) return null;

  const activeProviderMeta =
    CLOUD_PROVIDER_OPTIONS.find((p) => p.id === provider) ?? CLOUD_PROVIDER_OPTIONS[0];

  function handleSelectMode(nextMode: LLMMode) {
    setMode(nextMode);
    if (nextMode === "cloud" && !model.trim()) {
      setModel(activeProviderMeta.defaultModel);
    } else if (nextMode === "self_hosted" && CLOUD_PROVIDER_OPTIONS.some((p) => p.models.includes(model))) {
      setModel("");
    }
  }

  function handleSelectProvider(nextProvider: CloudProvider) {
    setProvider(nextProvider);
    const meta = CLOUD_PROVIDER_OPTIONS.find((p) => p.id === nextProvider);
    if (meta) {
      setModel(meta.defaultModel);
    }
  }

  function handleSave() {
    const next: LLMSettings = {
      mode,
      provider,
      model: model.trim(),
      apiKey: apiKey.trim(),
      baseUrl: baseUrl.trim(),
      persistInLocalStorage,
    };
    saveLLMSettings(next);
    onSaved(next);
    onClose();
  }

  function handleReset() {
    clearLLMSettings();
    const resetState = { ...DEFAULT_LLM_SETTINGS };
    setMode(resetState.mode);
    setProvider(resetState.provider);
    setModel(resetState.model);
    setApiKey(resetState.apiKey);
    setBaseUrl(resetState.baseUrl);
    setPersistInLocalStorage(resetState.persistInLocalStorage);
    onSaved(resetState);
    onClose();
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Model and Keys Settings"
      className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm"
    >
      <div className="w-full max-w-md h-full bg-neutral-900 border-l border-neutral-800 shadow-2xl flex flex-col">
        <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-800">
          <div className="flex items-center gap-2.5">
            <KeyRound className="h-4 w-4 text-indigo-400" />
            <div>
              <h3 className="text-sm font-bold text-white">Model &amp; Keys (BYOK)</h3>
              <p className="text-[11px] text-neutral-400">
                Route requests via self-hosted Ollama/vLLM or your own cloud API key.
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close settings drawer"
            className="text-neutral-400 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-5 text-xs">
          {/* Mode Toggle */}
          <div className="space-y-2">
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
              Inference Mode
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => handleSelectMode("self_hosted")}
                className={`p-3 rounded-xl border text-left transition flex items-start gap-2.5 ${
                  mode === "self_hosted"
                    ? "bg-indigo-600/15 border-indigo-500 text-white"
                    : "bg-neutral-950 border-neutral-800 text-neutral-400 hover:border-neutral-700"
                }`}
              >
                <Server className="h-4 w-4 text-indigo-400 shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold">Self-Hosted</div>
                  <div className="text-[10px] text-neutral-500 mt-0.5">
                    Ollama, LM Studio, vLLM
                  </div>
                </div>
              </button>
              <button
                type="button"
                onClick={() => handleSelectMode("cloud")}
                className={`p-3 rounded-xl border text-left transition flex items-start gap-2.5 ${
                  mode === "cloud"
                    ? "bg-indigo-600/15 border-indigo-500 text-white"
                    : "bg-neutral-950 border-neutral-800 text-neutral-400 hover:border-neutral-700"
                }`}
              >
                <Cloud className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold">Cloud API Key</div>
                  <div className="text-[10px] text-neutral-500 mt-0.5">
                    OpenAI, Claude, Gemini, DeepSeek
                  </div>
                </div>
              </button>
            </div>
          </div>

          {mode === "cloud" && (
            <div className="space-y-2">
              <label
                htmlFor="llm-cloud-provider"
                className="block text-[11px] font-semibold uppercase tracking-wider text-neutral-400"
              >
                Cloud Provider
              </label>
              <select
                id="llm-cloud-provider"
                value={provider}
                onChange={(e) => handleSelectProvider(e.target.value as CloudProvider)}
                className="w-full rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 text-white focus:outline-none focus:border-indigo-500"
              >
                {CLOUD_PROVIDER_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {activeProviderMeta.models.map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => setModel(preset)}
                    className={`px-2 py-1 rounded text-[11px] border transition ${
                      model === preset
                        ? "bg-indigo-600/20 border-indigo-500 text-indigo-300"
                        : "bg-neutral-950 border-neutral-800 text-neutral-400 hover:text-neutral-200"
                    }`}
                  >
                    {preset}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Model String */}
          <div className="space-y-1.5">
            <label
              htmlFor="llm-model-input"
              className="block text-[11px] font-semibold uppercase tracking-wider text-neutral-400"
            >
              Model Identifier (LiteLLM)
            </label>
            <input
              id="llm-model-input"
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder={
                mode === "self_hosted"
                  ? "ollama/llama3.1:8b (leave blank for server default)"
                  : activeProviderMeta.defaultModel
              }
              className="w-full rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 text-white placeholder-neutral-600 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          {/* API Key */}
          <div className="space-y-1.5">
            <label
              htmlFor="llm-api-key-input"
              className="block text-[11px] font-semibold uppercase tracking-wider text-neutral-400"
            >
              {mode === "cloud" ? "API Key" : "Optional API Key (vLLM / Proxy)"}
            </label>
            <div className="relative">
              <input
                id="llm-api-key-input"
                type={showKey ? "text" : "password"}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={
                  mode === "cloud" ? "sk-... / AIza... / sk-ant-..." : "Optional bearer key"
                }
                className="w-full rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 pr-9 text-white placeholder-neutral-600 focus:outline-none focus:border-indigo-500 font-mono"
              />
              <button
                type="button"
                onClick={() => setShowKey((prev) => !prev)}
                aria-label={showKey ? "Hide API key" : "Show API key"}
                className="absolute right-2.5 top-2.5 text-neutral-500 hover:text-neutral-200"
              >
                {showKey ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              </button>
            </div>
          </div>

          {/* Custom Base URL */}
          <div className="space-y-1.5">
            <label
              htmlFor="llm-base-url-input"
              className="block text-[11px] font-semibold uppercase tracking-wider text-neutral-400"
            >
              {mode === "self_hosted" ? "Endpoint Base URL" : "Optional Custom Base URL"}
            </label>
            <input
              id="llm-base-url-input"
              type="url"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder={
                mode === "self_hosted"
                  ? "http://localhost:11434 or http://localhost:1234/v1"
                  : "https://openrouter.ai/api/v1 (optional)"
              }
              className="w-full rounded-lg bg-neutral-950 border border-neutral-800 px-3 py-2 text-white placeholder-neutral-600 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          {/* Persistence Choice */}
          <div className="p-3.5 rounded-xl bg-neutral-950 border border-neutral-800 space-y-2.5">
            <label className="flex items-start gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={persistInLocalStorage}
                onChange={(e) => setPersistInLocalStorage(e.target.checked)}
                className="mt-0.5 rounded border-neutral-700 bg-neutral-900 text-indigo-600 focus:ring-indigo-500"
              />
              <div>
                <div className="font-medium text-neutral-200">
                  Remember key in localStorage across browser restarts
                </div>
                <div className="text-[11px] text-neutral-500 mt-0.5">
                  Unchecked (default) stores credentials in sessionStorage only and clears them
                  when this tab closes.
                </div>
              </div>
            </label>
            <div className="flex items-start gap-2 text-[11px] text-amber-300/90 pt-1 border-t border-neutral-800/80">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span>
                Keys are sent per-request via HTTP headers and never persisted to the database.
                Embeddings remain local (768d ONNX) with zero re-indexing needed.
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between gap-2 px-6 py-4 border-t border-neutral-800 bg-neutral-950/60">
          <button
            type="button"
            onClick={handleReset}
            className="px-3 py-2 rounded-lg text-xs text-neutral-400 hover:text-white transition"
          >
            Reset Default
          </button>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3 py-2 rounded-lg text-xs text-neutral-400 hover:text-white transition"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleSave}
              className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow transition"
            >
              Save Settings
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

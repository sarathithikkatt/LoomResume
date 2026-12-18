"use client";

import { useState } from "react";
import { Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";

interface ChatTabProps {
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
}

export function ChatTab({ messages, setMessages }: ChatTabProps) {
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);

  async function handleSendMessage() {
    if (!chatInput.trim() || chatLoading) return;
    const msg = chatInput.trim();
    setChatInput("");
    setMessages((prev) => [...prev, { sender: "user", text: msg }, { sender: "loom", text: "" }]);
    setChatLoading(true);
    try {
      await api.streamChat(msg, (evt) => {
        if (evt.type === "chunk" && typeof evt.delta === "string") {
          setMessages((prev) => {
            const copy = [...prev];
            const last = copy[copy.length - 1];
            if (last && last.sender === "loom") {
              copy[copy.length - 1] = { ...last, text: last.text + evt.delta };
            }
            return copy;
          });
        } else if (evt.type === "complete" && typeof evt.response === "string") {
          setMessages((prev) => {
            const copy = [...prev];
            const last = copy[copy.length - 1];
            if (last && last.sender === "loom") {
              copy[copy.length - 1] = { ...last, text: evt.response as string };
            }
            return copy;
          });
        } else if (evt.type === "error" && typeof evt.error === "string") {
          throw new Error(evt.error);
        }
      });
    } catch (err: unknown) {
      setMessages((prev) => {
        const copy = [...prev];
        copy[copy.length - 1] = {
          sender: "loom",
          text:
            "Error connecting to Loom AI: " +
            (err instanceof Error ? err.message : String(err)),
        };
        return copy;
      });
    } finally {
      setChatLoading(false);
    }
  }

  return (
    <div className="max-w-3xl mx-auto h-[calc(100vh-12rem)] flex flex-col justify-between rounded-xl bg-neutral-900 border border-neutral-800 overflow-hidden">
      <div className="p-4 border-b border-neutral-800 bg-neutral-900/80 flex items-center gap-2">
        <Sparkles className="h-4 w-4 text-indigo-400" />
        <span className="text-xs font-semibold text-white">Loom Career Identity Assistant</span>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.sender === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[80%] rounded-xl px-4 py-2.5 text-xs leading-relaxed ${
                m.sender === "user"
                  ? "bg-indigo-600 text-white"
                  : "bg-neutral-950 text-neutral-200 border border-neutral-800"
              }`}
            >
              {m.text || (chatLoading && i === messages.length - 1 ? "Loom is thinking..." : "")}
            </div>
          </div>
        ))}
      </div>

      <div className="p-3 border-t border-neutral-800 bg-neutral-950 flex gap-2">
        <input
          type="text"
          value={chatInput}
          onChange={(e) => setChatInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSendMessage()}
          placeholder="Ask Loom to refine a bullet, prepare an interview answer, or suggest trade-offs..."
          className="flex-1 rounded-lg bg-neutral-900 border border-neutral-800 px-3 py-2 text-xs text-neutral-200 placeholder-neutral-500 focus:outline-none focus:border-indigo-500"
        />
        <button
          onClick={handleSendMessage}
          disabled={chatLoading || !chatInput.trim()}
          className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium transition disabled:opacity-50"
        >
          Send
        </button>
      </div>
    </div>
  );
}

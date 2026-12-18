"use client";

import type { MockInterview } from "@/lib/types";

interface MockInterviewCardProps {
  mockInterview: MockInterview;
}

export function MockInterviewCard({ mockInterview }: MockInterviewCardProps) {
  return (
    <div className="p-6 rounded-xl bg-neutral-900 border border-neutral-800 space-y-4">
      <h3 className="text-base font-bold text-white border-b border-neutral-800 pb-3">
        Bar-Raiser Technical Mock Interview Questions
      </h3>
      <div className="space-y-3">
        {mockInterview.interview_questions.map((q, idx) => (
          <div
            key={idx}
            className="p-4 rounded-xl bg-neutral-950 border border-neutral-800 space-y-2"
          >
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold text-sky-400 px-2 py-0.5 rounded bg-sky-950/60 border border-sky-800/40">
                {q.topic}
              </span>
            </div>
            <p className="text-sm font-medium text-white">{q.question}</p>
            <div className="text-xs text-neutral-400 bg-neutral-900 p-2.5 rounded border border-neutral-850">
              <span className="font-semibold text-neutral-300">What to look for:</span>{" "}
              {q.what_to_look_for}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

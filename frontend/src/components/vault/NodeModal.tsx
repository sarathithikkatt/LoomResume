"use client";

import { useState } from "react";
import { X } from "lucide-react";

export interface NodeFormValues {
  company: string;
  role: string;
  duration: string;
  raw_text: string;
  tags: string;
}

interface NodeModalProps {
  isOpen: boolean;
  editingNodeId: string | null;
  initialValues: NodeFormValues;
  onClose: () => void;
  onSave: (values: NodeFormValues) => Promise<void>;
}

export function NodeModal({
  isOpen,
  editingNodeId,
  initialValues,
  onClose,
  onSave,
}: NodeModalProps) {
  const [form, setForm] = useState<NodeFormValues>(initialValues);
  const [saving, setSaving] = useState(false);

  if (!isOpen) return null;

  async function handleSubmit() {
    if (!form.company.trim() || !form.role.trim() || !form.raw_text.trim()) {
      alert("Company, Role, and Achievement Bullet Text are required.");
      return;
    }
    setSaving(true);
    try {
      await onSave(form);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <div className="w-full max-w-lg rounded-2xl bg-neutral-900 border border-neutral-800 p-6 shadow-2xl space-y-4">
        <div className="flex items-center justify-between border-b border-neutral-800 pb-3">
          <h3 className="text-sm font-bold text-white">
            {editingNodeId ? "Edit Experience Bullet" : "Add New Experience Bullet"}
          </h3>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="text-neutral-400 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
                Company *
              </label>
              <input
                type="text"
                value={form.company}
                onChange={(e) => setForm({ ...form, company: e.target.value })}
                placeholder="e.g. Stripe, Uber, Microsoft"
                className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
                Role / Title *
              </label>
              <input
                type="text"
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value })}
                placeholder="e.g. Senior Backend Engineer"
                className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white focus:outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          <div>
            <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
              Duration
            </label>
            <input
              type="text"
              value={form.duration}
              onChange={(e) => setForm({ ...form, duration: e.target.value })}
              placeholder="e.g. 2023 - Present"
              className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white focus:outline-none focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
              Achievement Bullet Text * (Stored in Vault &amp; Embedded in Vector DB)
            </label>
            <textarea
              value={form.raw_text}
              onChange={(e) => setForm({ ...form, raw_text: e.target.value })}
              placeholder="e.g. Architected event streaming pipeline using Kafka and Go, reducing latency by 60%..."
              rows={4}
              className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white focus:outline-none focus:border-indigo-500 leading-relaxed font-sans"
            />
          </div>

          <div>
            <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
              Technical Tags (comma-separated)
            </label>
            <input
              type="text"
              value={form.tags}
              onChange={(e) => setForm({ ...form, tags: e.target.value })}
              placeholder="e.g. Go, Kafka, AWS, Kubernetes"
              className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white focus:outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2 border-t border-neutral-800">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg text-xs text-neutral-400 hover:text-white"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={saving}
            className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow transition disabled:opacity-50"
          >
            {saving ? "Saving..." : editingNodeId ? "Save Changes" : "Create Bullet"}
          </button>
        </div>
      </div>
    </div>
  );
}

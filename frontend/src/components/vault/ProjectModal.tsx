"use client";

import { useState } from "react";
import { X } from "lucide-react";

export interface ProjectFormValues {
  name: string;
  description: string;
  tags: string;
}

interface ProjectModalProps {
  isOpen: boolean;
  editingProjectId: string | null;
  initialValues: ProjectFormValues;
  onClose: () => void;
  onSave: (values: ProjectFormValues) => Promise<void>;
}

export function ProjectModal({
  isOpen,
  editingProjectId,
  initialValues,
  onClose,
  onSave,
}: ProjectModalProps) {
  const [form, setForm] = useState<ProjectFormValues>(initialValues);
  const [saving, setSaving] = useState(false);

  if (!isOpen) return null;

  async function handleSubmit() {
    if (!form.name.trim() || !form.description.trim()) {
      alert("Project Name and Description are required.");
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
            {editingProjectId ? "Edit Project" : "Add New Project"}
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
          <div>
            <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
              Project Name *
            </label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. Distributed In-Memory Cache"
              className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white focus:outline-none focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
              Project Description *
            </label>
            <textarea
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="e.g. High-throughput tiered storage engine implemented in Rust with Raft consensus..."
              rows={4}
              className="w-full rounded-lg bg-neutral-950 border border-neutral-800 p-2 text-white focus:outline-none focus:border-indigo-500 leading-relaxed font-sans"
            />
          </div>

          <div>
            <label className="block text-neutral-400 mb-1 font-semibold uppercase tracking-wider text-[10px]">
              Technologies / Tags (comma-separated)
            </label>
            <input
              type="text"
              value={form.tags}
              onChange={(e) => setForm({ ...form, tags: e.target.value })}
              placeholder="e.g. Rust, Raft, RocksDB, gRPC"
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
            {saving ? "Saving..." : editingProjectId ? "Save Changes" : "Create Project"}
          </button>
        </div>
      </div>
    </div>
  );
}

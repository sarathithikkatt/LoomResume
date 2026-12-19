"use client";

import { useState } from "react";
import { FileUp, Pencil, Plus, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import type { EducationEntry, VaultData, VaultNode, VaultProject } from "@/lib/types";
import { ImportResumeModal } from "./ImportResumeModal";
import { NodeFormValues, NodeModal } from "./NodeModal";
import { ProjectFormValues, ProjectModal } from "./ProjectModal";

function normalizeEducationList(
  edu: EducationEntry | EducationEntry[] | null | undefined
): EducationEntry[] {
  if (!edu) return [];
  return Array.isArray(edu) ? edu : [edu];
}

interface VaultTabProps {
  vault: VaultData | null;
  loading: boolean;
  onRefresh: () => Promise<void>;
  onToast: (message: string) => void;
}

export function VaultTab({ vault, loading, onRefresh, onToast }: VaultTabProps) {
  const [isEditingSummary, setIsEditingSummary] = useState(false);
  const [summaryInput, setSummaryInput] = useState("");
  const [isEditingEducation, setIsEditingEducation] = useState(false);
  const [eduDegree, setEduDegree] = useState("");
  const [eduInstitution, setEduInstitution] = useState("");
  const [eduDuration, setEduDuration] = useState("");
  const [eduStats, setEduStats] = useState("");
  const [eduAwards, setEduAwards] = useState("");

  const [isNodeModalOpen, setIsNodeModalOpen] = useState(false);
  const [editingNodeId, setEditingNodeId] = useState<string | null>(null);
  const [nodeFormInitial, setNodeFormInitial] = useState<NodeFormValues>({
    company: "",
    role: "",
    duration: "",
    raw_text: "",
    tags: "",
  });

  const [isAddingSkill, setIsAddingSkill] = useState(false);
  const [newSkillName, setNewSkillName] = useState("");
  const [newSkillCategory, setNewSkillCategory] = useState("Technical Skills");

  const [isProjectModalOpen, setIsProjectModalOpen] = useState(false);
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [projectFormInitial, setProjectFormInitial] = useState<ProjectFormValues>({
    name: "",
    description: "",
    tags: "",
  });

  const [isImportModalOpen, setIsImportModalOpen] = useState(false);

  async function handleSaveSummary() {
    try {
      await api.updateProfile({ summary: summaryInput });
      await onRefresh();
      setIsEditingSummary(false);
    } catch (err: unknown) {
      onToast("Failed to update summary: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  function handleOpenEditEducation() {
    const first = normalizeEducationList(vault?.user?.education)[0] || {};
    setEduDegree(first.degree || "");
    setEduInstitution(first.institution || "");
    setEduDuration(first.duration || "");
    setEduStats(first.stats || "");
    setEduAwards((first.awards || []).join("\n"));
    setIsEditingEducation(true);
  }

  async function handleSaveEducation() {
    const existingList = normalizeEducationList(vault?.user?.education);
    const updatedPrimary: EducationEntry = {
      degree: eduDegree.trim(),
      institution: eduInstitution.trim(),
      duration: eduDuration.trim(),
      stats: eduStats.trim(),
      awards: eduAwards
        .split("\n")
        .map((a) => a.trim())
        .filter(Boolean),
    };
    const isEmpty =
      !updatedPrimary.degree &&
      !updatedPrimary.institution &&
      !updatedPrimary.stats &&
      (updatedPrimary.awards?.length || 0) === 0;
    const payload =
      existingList.length > 1
        ? isEmpty
          ? existingList.slice(1)
          : [updatedPrimary, ...existingList.slice(1)]
        : isEmpty
          ? null
          : updatedPrimary;
    try {
      await api.updateProfile({ education: payload });
      await onRefresh();
      setIsEditingEducation(false);
    } catch (err: unknown) {
      onToast("Failed to update education: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  function handleOpenAddNode() {
    setEditingNodeId(null);
    setNodeFormInitial({ company: "", role: "", duration: "", raw_text: "", tags: "" });
    setIsNodeModalOpen(true);
  }

  function handleOpenEditNode(node: VaultNode) {
    setEditingNodeId(node.id);
    setNodeFormInitial({
      company: node.company,
      role: node.role,
      duration: node.duration || "",
      raw_text: node.raw_text,
      tags: (node.tags || []).join(", "),
    });
    setIsNodeModalOpen(true);
  }

  async function handleSaveNode(values: NodeFormValues) {
    const tagsArray = values.tags
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    try {
      if (editingNodeId) {
        await api.updateNode(editingNodeId, {
          company: values.company,
          role: values.role,
          duration: values.duration,
          raw_text: values.raw_text,
          tags: tagsArray,
        });
      } else {
        await api.createNode({
          company: values.company,
          role: values.role,
          duration: values.duration,
          raw_text: values.raw_text,
          tags: tagsArray,
        });
      }
      setIsNodeModalOpen(false);
      await onRefresh();
    } catch (err: unknown) {
      onToast("Failed to save node: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  async function handleDeleteNode(nodeId: string) {
    if (!confirm("Are you sure you want to delete this achievement node from the vault?")) return;
    try {
      await api.deleteNode(nodeId);
      await onRefresh();
    } catch (err: unknown) {
      onToast("Failed to delete node: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  async function handleAddSkill() {
    if (!newSkillName.trim()) return;
    try {
      await api.createSkill({
        skill_name: newSkillName.trim(),
        category: newSkillCategory.trim() || "Technical Skills",
      });
      setNewSkillName("");
      setIsAddingSkill(false);
      await onRefresh();
    } catch (err: unknown) {
      onToast("Failed to add skill: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  async function handleDeleteSkill(skillId: string) {
    try {
      await api.deleteSkill(skillId);
      await onRefresh();
    } catch (err: unknown) {
      onToast("Failed to delete skill: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  function handleOpenAddProject() {
    setEditingProjectId(null);
    setProjectFormInitial({ name: "", description: "", tags: "" });
    setIsProjectModalOpen(true);
  }

  function handleOpenEditProject(project: VaultProject) {
    setEditingProjectId(project.id);
    setProjectFormInitial({
      name: project.name,
      description: project.description || "",
      tags: (project.tags || []).join(", "),
    });
    setIsProjectModalOpen(true);
  }

  async function handleSaveProject(values: ProjectFormValues) {
    const tagsArray = values.tags
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    try {
      if (editingProjectId) {
        await api.updateProject(editingProjectId, {
          name: values.name,
          description: values.description,
          tags: tagsArray,
        });
      } else {
        await api.createProject({
          name: values.name,
          description: values.description,
          tags: tagsArray,
        });
      }
      setIsProjectModalOpen(false);
      await onRefresh();
    } catch (err: unknown) {
      onToast("Failed to save project: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  async function handleDeleteProject(projectId: string) {
    if (!confirm("Are you sure you want to delete this project?")) return;
    try {
      await api.deleteProject(projectId);
      await onRefresh();
    } catch (err: unknown) {
      onToast("Failed to delete project: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">The Experience Vault</h2>
          <p className="text-sm text-neutral-400">
            Living database of your raw achievements, project metrics, and technical skills.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-xs bg-neutral-900 border border-neutral-800 px-3 py-1.5 rounded-lg text-neutral-300">
            Total Nodes: <span className="text-indigo-400 font-semibold">{vault?.nodes.length || 0}</span>
          </div>
          <button
            onClick={() => setIsImportModalOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-neutral-800 hover:bg-neutral-700 text-neutral-200 text-xs font-semibold border border-neutral-700 transition"
          >
            <FileUp className="h-3.5 w-3.5" />
            Import Resume
          </button>
          <button
            onClick={handleOpenAddNode}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow transition"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Bullet
          </button>
        </div>
      </div>

      {loading ? (
        <div className="py-20 text-center text-neutral-500">Loading vault records...</div>
      ) : (
        <>
          {/* Personal Summary Card */}
          <div className="p-5 rounded-xl bg-neutral-900 border border-neutral-800 space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-xs font-semibold text-neutral-400 uppercase tracking-wider">
                Master Profile Summary
              </div>
              {!isEditingSummary && (
                <button
                  onClick={() => {
                    setSummaryInput(vault?.user?.summary || "");
                    setIsEditingSummary(true);
                  }}
                  className="flex items-center gap-1 text-xs text-neutral-400 hover:text-white transition"
                >
                  <Pencil className="h-3 w-3" />
                  Edit
                </button>
              )}
            </div>
            {isEditingSummary ? (
              <div className="space-y-3 pt-1">
                <textarea
                  value={summaryInput}
                  onChange={(e) => setSummaryInput(e.target.value)}
                  rows={3}
                  className="w-full rounded-lg bg-neutral-950 border border-neutral-700 p-3 text-xs text-neutral-200 focus:outline-none focus:border-indigo-500"
                />
                <div className="flex justify-end gap-2">
                  <button
                    onClick={() => setIsEditingSummary(false)}
                    className="px-3 py-1 rounded text-xs text-neutral-400 hover:text-white"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleSaveSummary}
                    className="px-3 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
                  >
                    Save Summary
                  </button>
                </div>
              </div>
            ) : (
              <p className="text-sm text-neutral-200 leading-relaxed">
                {vault?.user?.summary || "No master summary provided yet."}
              </p>
            )}
          </div>

          {/* Bullet Point Nodes List */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-300 uppercase tracking-wider">
                Experience Nodes ({vault?.nodes.length || 0})
              </h3>
              <button
                onClick={handleOpenAddNode}
                className="flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300 font-medium"
              >
                <Plus className="h-3.5 w-3.5" /> Add Achievement Bullet
              </button>
            </div>
            <div className="grid gap-3">
              {vault?.nodes.map((node) => (
                <div
                  key={node.id}
                  className="p-4 rounded-xl bg-neutral-900/60 border border-neutral-800 hover:border-neutral-700 transition space-y-2"
                >
                  <div className="flex items-baseline justify-between mb-1">
                    <div className="text-sm font-bold text-white">
                      {node.company}{" "}
                      <span className="font-normal text-neutral-400">&mdash; {node.role}</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="text-xs text-neutral-500 font-mono">{node.duration}</div>
                      <button
                        onClick={() => handleOpenEditNode(node)}
                        title="Edit Bullet"
                        className="text-neutral-500 hover:text-neutral-300 transition"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => handleDeleteNode(node.id)}
                        title="Delete Bullet"
                        className="text-neutral-500 hover:text-rose-400 transition"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <p className="text-sm text-neutral-300 leading-relaxed">{node.raw_text}</p>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {node.tags.map((tag, idx) => (
                      <span
                        key={idx}
                        className="text-xs px-2 py-0.5 rounded-md bg-neutral-800 text-neutral-300 border border-neutral-700/50"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Key Projects Section */}
          <div className="space-y-3 pt-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-300 uppercase tracking-wider">
                Key Projects ({vault?.projects.length || 0})
              </h3>
              <button
                onClick={handleOpenAddProject}
                className="flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300 font-medium"
              >
                <Plus className="h-3.5 w-3.5" /> Add Project
              </button>
            </div>
            <div className="grid gap-3">
              {(vault?.projects || []).map((p) => (
                <div
                  key={p.id}
                  className="p-4 rounded-xl bg-neutral-900/60 border border-neutral-800 hover:border-neutral-700 transition space-y-2"
                >
                  <div className="flex items-baseline justify-between">
                    <span className="text-sm font-bold text-white">{p.name}</span>
                    <div className="flex items-center gap-3">
                      <button
                        onClick={() => handleOpenEditProject(p)}
                        title="Edit Project"
                        className="text-neutral-500 hover:text-neutral-300 transition"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => handleDeleteProject(p.id)}
                        title="Delete Project"
                        className="text-neutral-500 hover:text-rose-400 transition"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <p className="text-xs text-neutral-300 leading-relaxed">{p.description}</p>
                  <div className="flex flex-wrap gap-1.5">
                    {p.tags.map((tag, idx) => (
                      <span
                        key={idx}
                        className="text-xs px-2 py-0.5 rounded-md bg-neutral-800 text-neutral-400 border border-neutral-700/50"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Skills Grid */}
          <div className="space-y-3 pt-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-neutral-300 uppercase tracking-wider">
                Master Skills Profile ({vault?.skills.length || 0})
              </h3>
              <button
                onClick={() => setIsAddingSkill(!isAddingSkill)}
                className="flex items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300 font-medium"
              >
                <Plus className="h-3.5 w-3.5" /> Add Skill
              </button>
            </div>

            {isAddingSkill && (
              <div className="p-3 rounded-lg bg-neutral-900 border border-neutral-750 flex flex-wrap gap-2 items-center">
                <input
                  type="text"
                  value={newSkillName}
                  onChange={(e) => setNewSkillName(e.target.value)}
                  placeholder="Skill name (e.g. Rust, Kafka, Kubernetes)..."
                  className="text-xs rounded bg-neutral-950 border border-neutral-700 px-2.5 py-1.5 text-white flex-1 min-w-[150px] focus:outline-none focus:border-indigo-500"
                />
                <input
                  type="text"
                  value={newSkillCategory}
                  onChange={(e) => setNewSkillCategory(e.target.value)}
                  placeholder="Category (e.g. Languages, Cloud)..."
                  className="text-xs rounded bg-neutral-950 border border-neutral-700 px-2.5 py-1.5 text-neutral-300 w-44 focus:outline-none focus:border-indigo-500"
                />
                <button
                  onClick={handleAddSkill}
                  className="px-3 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
                >
                  Add
                </button>
                <button
                  onClick={() => setIsAddingSkill(false)}
                  className="px-2 py-1.5 text-xs text-neutral-400 hover:text-white"
                >
                  Cancel
                </button>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              {vault?.skills.map((s) => (
                <span
                  key={s.id}
                  className="group inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-lg bg-neutral-900 border border-neutral-800 text-indigo-300 font-medium"
                >
                  {s.skill_name}
                  <button
                    onClick={() => handleDeleteSkill(s.id)}
                    title="Remove Skill"
                    className="text-neutral-500 hover:text-rose-400 transition"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          </div>

          {/* Education Card */}
          <div className="p-5 rounded-xl bg-neutral-900 border border-neutral-800 space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-xs font-semibold text-neutral-400 uppercase tracking-wider">
                Education &amp; Credentials
              </div>
              {!isEditingEducation && (
                <button
                  onClick={handleOpenEditEducation}
                  className="flex items-center gap-1 text-xs text-neutral-400 hover:text-white transition"
                >
                  <Pencil className="h-3 w-3" />
                  {normalizeEducationList(vault?.user?.education).length > 0 ? "Edit" : "Add Education"}
                </button>
              )}
            </div>
            {isEditingEducation ? (
              <div className="space-y-3 pt-1">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input
                    type="text"
                    value={eduDegree}
                    onChange={(e) => setEduDegree(e.target.value)}
                    placeholder="Degree (e.g. B.Tech, Computer Science)"
                    className="rounded-lg bg-neutral-950 border border-neutral-700 px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                  <input
                    type="text"
                    value={eduInstitution}
                    onChange={(e) => setEduInstitution(e.target.value)}
                    placeholder="Institution (e.g. Stanford University)"
                    className="rounded-lg bg-neutral-950 border border-neutral-700 px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                  <input
                    type="text"
                    value={eduDuration}
                    onChange={(e) => setEduDuration(e.target.value)}
                    placeholder="Duration / Graduation (e.g. 2018 – 2022)"
                    className="rounded-lg bg-neutral-950 border border-neutral-700 px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                  <input
                    type="text"
                    value={eduStats}
                    onChange={(e) => setEduStats(e.target.value)}
                    placeholder="GPA / Honors (e.g. CGPA: 3.9 / 4.0)"
                    className="rounded-lg bg-neutral-950 border border-neutral-700 px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                </div>
                <textarea
                  rows={2}
                  value={eduAwards}
                  onChange={(e) => setEduAwards(e.target.value)}
                  placeholder="Awards / Publications (one per line)"
                  className="w-full rounded-lg bg-neutral-950 border border-neutral-700 p-3 text-xs text-neutral-200 focus:outline-none focus:border-indigo-500"
                />
                <div className="flex justify-end gap-2">
                  <button
                    onClick={() => setIsEditingEducation(false)}
                    className="px-3 py-1 rounded text-xs text-neutral-400 hover:text-white"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={handleSaveEducation}
                    className="px-3 py-1 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
                  >
                    Save Education
                  </button>
                </div>
              </div>
            ) : normalizeEducationList(vault?.user?.education).length > 0 ? (
              <div className="space-y-3">
                {normalizeEducationList(vault?.user?.education).map((edu, idx) => (
                  <div key={idx} className="space-y-1">
                    <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                      <span className="font-semibold text-white">
                        {edu.degree}
                        {edu.institution && (
                          <span className="font-normal text-neutral-400"> &mdash; {edu.institution}</span>
                        )}
                      </span>
                      {edu.duration && (
                        <span className="text-xs text-neutral-500 font-mono">{edu.duration}</span>
                      )}
                    </div>
                    {edu.stats && <p className="text-xs text-indigo-300">{edu.stats}</p>}
                    {edu.awards && edu.awards.length > 0 && (
                      <ul className="list-disc list-inside text-xs text-neutral-400 space-y-0.5">
                        {edu.awards.map((award, aIdx) => (
                          <li key={aIdx}>{award}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-neutral-500">
                No education recorded yet. Add your degree and academic credentials for Finance, Clinical, or Academic audits.
              </p>
            )}
          </div>
        </>
      )}

      <NodeModal
        key={`node-${editingNodeId ?? "new"}-${isNodeModalOpen}`}
        isOpen={isNodeModalOpen}
        editingNodeId={editingNodeId}
        initialValues={nodeFormInitial}
        onClose={() => setIsNodeModalOpen(false)}
        onSave={handleSaveNode}
      />

      <ProjectModal
        key={`project-${editingProjectId ?? "new"}-${isProjectModalOpen}`}
        isOpen={isProjectModalOpen}
        editingProjectId={editingProjectId}
        initialValues={projectFormInitial}
        onClose={() => setIsProjectModalOpen(false)}
        onSave={handleSaveProject}
      />

      <ImportResumeModal
        isOpen={isImportModalOpen}
        onClose={() => setIsImportModalOpen(false)}
        onImported={async () => {
          await onRefresh();
          onToast("Experience Vault populated from imported resume!");
        }}
      />
    </div>
  );
}

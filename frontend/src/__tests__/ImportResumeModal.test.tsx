import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ImportResumeModal } from "@/components/vault/ImportResumeModal";

const { parseResumeMock, commitProfileMock } = vi.hoisted(() => ({
  parseResumeMock: vi.fn(),
  commitProfileMock: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  api: {
    parseResume: parseResumeMock,
    commitProfile: commitProfileMock,
  },
}));

describe("ImportResumeModal", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows validation error for unsupported extension and oversized files", () => {
    render(<ImportResumeModal isOpen={true} onClose={vi.fn()} onImported={vi.fn()} />);

    const input = screen.getByLabelText(/Select Resume File/i) as HTMLInputElement;

    const exeFile = new File(["MZ"], "malware.exe", { type: "application/x-msdownload" });
    fireEvent.change(input, { target: { files: [exeFile] } });
    expect(screen.getByRole("alert")).toHaveTextContent(/Unsupported file format/i);

    const bigFile = new File(["x"], "huge.pdf", { type: "application/pdf" });
    Object.defineProperty(bigFile, "size", { value: 6 * 1024 * 1024 });
    fireEvent.change(input, { target: { files: [bigFile] } });
    expect(screen.getByRole("alert")).toHaveTextContent(/5MB upload limit/i);
  });

  it("renders parsed bullets for editing and commits reviewed profile", async () => {
    const onImportedMock = vi.fn().mockResolvedValue(undefined);
    const onCloseMock = vi.fn();
    parseResumeMock.mockResolvedValue({
      personal_info: {
        name: "Sarath I S",
        label: "Staff Engineer",
        email: "sarath@example.com",
        phone: "",
        location: "",
        linkedin: "",
        github: "",
      },
      summary: "Backend architect.",
      experience: [
        {
          company: "One Impression",
          role: "SDE 2",
          duration: "2025 - Present",
          bullets: [
            { text: "Cut deployment time by 50%.", tags: ["ECS"] },
            { text: "Old noisy bullet.", tags: [] },
          ],
        },
      ],
      projects: [],
      skills: { languages: ["Go"] },
    });
    commitProfileMock.mockResolvedValue({
      status: "committed",
      user_id: "u1",
      user_email: "sarath@example.com",
      created: { experience_nodes: 1, projects: 0, skills: 1 },
      embeddings_enabled: true,
    });

    render(
      <ImportResumeModal isOpen={true} onClose={onCloseMock} onImported={onImportedMock} />
    );

    const input = screen.getByLabelText(/Select Resume File/i);
    const pdfFile = new File(["%PDF-1.4 sample"], "resume.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdfFile] } });
    fireEvent.click(screen.getByRole("button", { name: /Parse Resume Draft/i }));

    await waitFor(() => {
      expect(screen.getByText(/Extracted Experience Bullets/i)).toBeInTheDocument();
    });

    const bulletInput = screen.getByLabelText("Bullet 1-1") as HTMLTextAreaElement;
    expect(bulletInput.value).toBe("Cut deployment time by 50%.");

    fireEvent.change(bulletInput, { target: { value: "Cut deployment time by 50% via ECS." } });
    fireEvent.click(screen.getByLabelText("Remove bullet 2"));

    fireEvent.click(screen.getByRole("button", { name: /Commit to Experience Vault/i }));

    await waitFor(() => {
      expect(commitProfileMock).toHaveBeenCalledTimes(1);
    });
    const committedDraft = commitProfileMock.mock.calls[0][0];
    expect(committedDraft.experience[0].bullets).toHaveLength(1);
    expect(committedDraft.experience[0].bullets[0].text).toBe(
      "Cut deployment time by 50% via ECS."
    );
    expect(onImportedMock).toHaveBeenCalledTimes(1);
    expect(onCloseMock).toHaveBeenCalledTimes(1);
  });

  it("displays server parsing error message when parseResume rejects", async () => {
    parseResumeMock.mockRejectedValue(new Error("PDF appears to be a scanned image."));
    render(<ImportResumeModal isOpen={true} onClose={vi.fn()} onImported={vi.fn()} />);

    const input = screen.getByLabelText(/Select Resume File/i);
    const pdfFile = new File(["%PDF-1.4"], "scan.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [pdfFile] } });
    fireEvent.click(screen.getByRole("button", { name: /Parse Resume Draft/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/scanned image/i);
    });
  });
});

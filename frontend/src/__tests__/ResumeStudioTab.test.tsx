import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ResumeStudioTab } from "@/components/resume/ResumeStudioTab";

describe("ResumeStudioTab", () => {
  it("displays overflow warning banner when page_count > 1 and triggers auto-fit", () => {
    const onSwitchTemplate = vi.fn().mockResolvedValue(undefined);
    render(
      <ResumeStudioTab
        currentResume={{
          resume_id: "res-1",
          user_id: "user-1",
          final_content: "<h1>Resume HTML</h1>",
          page_count: 2,
          is_overflowing: true,
        }}
        selectedTemplate="modern"
        switchingTemplate={false}
        onSwitchTemplate={onSwitchTemplate}
      />
    );

    const banner = screen.getByRole("alert");
    expect(banner).toHaveTextContent(/2 pages/i);
    expect(banner).toHaveTextContent(/Page overflow detected/i);

    fireEvent.click(screen.getByRole("button", { name: /Auto-Fit to 1 Page/i }));
    expect(onSwitchTemplate).toHaveBeenCalledWith("modern", true);
  });

  it("hides overflow warning banner when page_count === 1", () => {
    render(
      <ResumeStudioTab
        currentResume={{
          resume_id: "res-1",
          user_id: "user-1",
          final_content: "<h1>Resume HTML</h1>",
          page_count: 1,
          is_overflowing: false,
        }}
        selectedTemplate="classic"
        switchingTemplate={false}
        onSwitchTemplate={vi.fn()}
      />
    );

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText(/Pages:/i)).toHaveTextContent("Pages: 1");
  });

  it("shows empty state when no resume has been generated", () => {
    render(
      <ResumeStudioTab
        currentResume={null}
        selectedTemplate="modern"
        switchingTemplate={false}
        onSwitchTemplate={vi.fn()}
      />
    );

    expect(screen.getByText(/No resume generated yet/i)).toBeInTheDocument();
  });
});

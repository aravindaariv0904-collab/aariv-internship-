import React from "react";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ResumeLibraryView } from "./ResumeLibraryView";

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

const listResumesMock = vi.fn();
const listEvidenceMock = vi.fn();
const getResumeDetailMock = vi.fn();

vi.mock("@/lib/api", () => ({
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    constructor(status: number, detail: string) {
      super(detail);
      this.status = status;
      this.detail = detail;
    }
  },
  api: {
    listResumes: (...args: unknown[]) => listResumesMock(...args),
    listEvidence: (...args: unknown[]) => listEvidenceMock(...args),
    getResumeDetail: (...args: unknown[]) => getResumeDetailMock(...args),
  },
}));

describe("ResumeLibraryView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const resumeSummary = {
      id: "r1",
      label: "Primary AI Resume",
      original_filename: "aravind.pdf",
      file_hash: "abcdef1234567890",
      file_size_bytes: 12000,
      mime_type: "application/pdf",
      version: 1,
      is_active: true,
      approved: true,
      page_count: 1,
      extraction_status: "EXTRACTED",
      extraction_quality: "HIGH",
      extraction_error: null,
      pdf_metadata_json: {},
      created_at: "2026-12-24T00:00:00Z",
      updated_at: "2026-12-24T00:00:00Z",
    };
    listResumesMock.mockResolvedValue([resumeSummary]);
    getResumeDetailMock.mockResolvedValue({
      ...resumeSummary,
      pages: [{ page_number: 1, char_count: 500, text_preview: "B.Tech CSE AI & ML Python C++" }],
      ocr_available: false,
      ocr_note: "OCR is a separately configurable future capability.",
    });
    listEvidenceMock.mockResolvedValue([
      {
        id: "ev1",
        claim_text: "Pursuing B.Tech in CSE at Kalasalingam Academy.",
        category: "education",
        source_type: "profile",
        source_reference_id: "p1",
        source_field_or_page: "career_profile:v1.education",
        verification_status: "USER_CONFIRMED",
        created_at: "2026-12-24T00:00:00Z",
        updated_at: "2026-12-24T00:00:00Z",
      },
      {
        id: "ev2",
        claim_text: "Built AARIV Career OS with Python and PostgreSQL.",
        category: "project",
        source_type: "resume",
        source_reference_id: "r1",
        source_field_or_page: "resume:v1:page_1",
        verification_status: "RESUME_EXTRACTED",
        created_at: "2026-12-24T00:00:00Z",
        updated_at: "2026-12-24T00:00:00Z",
      },
    ]);
  });

  it("displays extracted resume pages and distinguishes USER_CONFIRMED vs RESUME_EXTRACTED evidence", async () => {
    render(<ResumeLibraryView />);

    expect(await screen.findByText(/Primary AI Resume/i)).toBeInTheDocument();
    expect(screen.getByText(/B\.Tech CSE AI & ML Python C\+\+/i)).toBeInTheDocument();
    expect(screen.getByText("USER_CONFIRMED")).toBeInTheDocument();
    expect(screen.getByText("RESUME_EXTRACTED")).toBeInTheDocument();
  });
});

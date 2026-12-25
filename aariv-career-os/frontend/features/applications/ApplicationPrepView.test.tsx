import React from "react";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApplicationPrepView } from "./ApplicationPrepView";

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

const listPrepsMock = vi.fn();
const listOppsMock = vi.fn();
const listResumesMock = vi.fn();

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
    listPreparations: (...args: unknown[]) => listPrepsMock(...args),
    listOpportunities: (...args: unknown[]) => listOppsMock(...args),
    listResumes: (...args: unknown[]) => listResumesMock(...args),
  },
}));

describe("ApplicationPrepView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    listOppsMock.mockResolvedValue({ total: 0, items: [] });
    listResumesMock.mockResolvedValue([]);
    listPrepsMock.mockResolvedValue([
      {
        id: "prep-1",
        opportunity_id: "opp-1",
        opportunity_title: "AI Engineering Intern",
        employer_name: "HuggingFace",
        resume_id: "r1",
        resume: {
          id: "r1",
          label: "Primary AI Resume",
          original_filename: "aravind.pdf",
          file_hash: "abc123",
          file_size_bytes: 10000,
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
        },
        status: "PREPARED",
        preparation_status: "NEEDS_USER_INPUT",
        approved_for_preparation_at: null,
        submission_enabled: false,
        review_checklist: {},
        answers: [
          {
            id: "a1",
            question: "Do you require visa sponsorship?",
            question_type: "work_authorization",
            is_required: true,
            constraints_json: { requires_personal_confirmation: true },
            answer: "",
            answer_source: "user_input_required",
            supporting_evidence_ids: [],
            draft_status: "USER_INPUT_REQUIRED",
            user_review_status: "PENDING",
            missing_information: ["Requires explicit user input; never auto-inferred."],
            validation_errors: [],
            verification_status: "UNVERIFIED",
            approved_at: null,
            updated_at: "2026-12-24T00:00:00Z",
          },
        ],
        supporting_evidence: [],
        match_summary: {
          opportunity_id: "opp-1",
          resume_id: "r1",
          eligibility_authority_status: "PASS",
          supported_skills: ["Python"],
          missing_skills: [],
          relevant_projects: ["AARIV Career OS"],
          relevant_certifications: [],
          experience_gaps: [],
          education_compatibility: "PASS",
          resume_extraction_limitations: [],
          advisory_note: "Keyword similarity is not proof of eligibility.",
        },
        events: [],
        created_at: "2026-12-24T00:00:00Z",
        last_updated_at: "2026-12-24T00:00:00Z",
      },
    ]);
  });

  it("renders submission-disabled notice, Phase 3 eligibility authority, and USER_INPUT_REQUIRED warning", async () => {
    render(<ApplicationPrepView />);

    expect(await screen.findByText(/SUBMISSION DISABLED/i)).toBeInTheDocument();
    expect(screen.getByText(/Phase 3 Eligibility Authority: PASS/i)).toBeInTheDocument();
    expect(screen.getByText("USER_INPUT_REQUIRED")).toBeInTheDocument();
    expect(screen.getByText(/Requires explicit user input/i)).toBeInTheDocument();
  });
});

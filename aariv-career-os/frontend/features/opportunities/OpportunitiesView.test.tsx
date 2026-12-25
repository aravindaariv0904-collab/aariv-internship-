import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OpportunitiesView } from "./OpportunitiesView";

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

const listOpportunitiesMock = vi.fn();
const listSourcesMock = vi.fn();
const evaluateEligibilityMock = vi.fn();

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
    listOpportunities: (...args: unknown[]) => listOpportunitiesMock(...args),
    listSources: (...args: unknown[]) => listSourcesMock(...args),
    evaluateEligibility: (...args: unknown[]) => evaluateEligibilityMock(...args),
  },
}));

describe("OpportunitiesView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    listSourcesMock.mockResolvedValue([]);
    listOpportunitiesMock.mockResolvedValue({
      total: 1,
      items: [
        {
          id: "opp-1",
          source_id: null,
          employer_name: "HuggingFace",
          title: "[SAMPLE] Generative AI & LLM Engineering Intern",
          description: "Build Python LLM agents.",
          official_url: "https://huggingface.co/jobs",
          application_url: "https://apply.workable.com/huggingface/j/1/",
          application_url_verified: true,
          location: "Remote (Global)",
          country: "International",
          work_mode: "remote",
          internship_type: "private",
          stipend_amount: "2500.00",
          stipend_currency: "USD",
          deadline: "2027-01-15T00:00:00Z",
          source_type: "sample_fixture",
          authenticity_status: "VERIFIED",
          authenticity_notes: "Authorized ATS linked to official domain.",
          is_sample: true,
          dedupe_fingerprint: "abc",
          raw_metadata: {},
          discovered_at: "2026-12-24T00:00:00Z",
          last_verified_at: "2026-12-24T00:00:00Z",
          requirements: [],
          latest_assessment: null,
        },
      ],
    });
  });

  it("renders clearly labeled SAMPLE badge and displays eligibility evidence on evaluate", async () => {
    evaluateEligibilityMock.mockResolvedValueOnce({
      id: "elig-1",
      opportunity_id: "opp-1",
      user_id: "u1",
      profile_version: 1,
      overall_status: "PASS",
      score: "100.00",
      criteria: [
        {
          criterion: "graduation_year",
          status: "PASS",
          material: true,
          required: "2028,2029",
          observed: "2029",
          evidence: "Graduation year 2029 matches required cohort.",
        },
      ],
      missing_information: [],
      blocking_reasons: [],
      assessed_at: "2026-12-24T00:00:00Z",
    });

    render(<OpportunitiesView />);

    expect(await screen.findByText(/SAMPLE — NOT A REAL LISTING/i)).toBeInTheDocument();
    expect(screen.getByText(/HuggingFace/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /evaluate eligibility/i }));

    await waitFor(() => {
      expect(evaluateEligibilityMock).toHaveBeenCalledWith("opp-1", false);
      expect(screen.getByText(/Graduation year 2029 matches required cohort/i)).toBeInTheDocument();
    });
  });
});

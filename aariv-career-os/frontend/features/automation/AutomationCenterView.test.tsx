import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AutomationCenterView } from "./AutomationCenterView";

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

const getPolicyMock = vi.fn();
const listJobsMock = vi.fn();
const triggerRunMock = vi.fn();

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
    getPolicy: (...args: unknown[]) => getPolicyMock(...args),
    listAutomationJobs: (...args: unknown[]) => listJobsMock(...args),
    triggerDiscoveryRun: (...args: unknown[]) => triggerRunMock(...args),
  },
}));

describe("AutomationCenterView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getPolicyMock.mockResolvedValue({
      id: "pol-1",
      policy_version: 1,
      automation_enabled: true,
      auto_submit_enabled: false,
      allowed_opportunity_categories: ["PAID_REMOTE"],
      funding_rules: {},
      allowed_submission_conditions: {},
      exception_rules: [],
      active: true,
      updated_at: "2026-12-24T00:00:00Z",
    });
    listJobsMock.mockResolvedValue([]);
  });

  it("triggers a LangGraph discovery run and shows auto-submit lock and prompt-injection telemetry", async () => {
    const completedJob = {
      id: "11111111-2222-3333-4444-555555555555",
      user_id: "u1",
      job_type: "DISCOVERY",
      status: "COMPLETED",
      scheduled_at: "2026-12-24T10:00:00Z",
      started_at: "2026-12-24T10:00:00Z",
      completed_at: "2026-12-24T10:00:01Z",
      retry_count: 0,
      error_code: null,
      summary: {
        mode: "fixture_safe",
        auto_submit_disabled: true,
        checkpoint: {
          last_completed_stage: "audit",
          prompt_injection_warnings: 1,
          traces: [
            {
              stage: "discovery",
              agent_name: "DiscoveryAgent",
              status: "COMPLETED",
              attempts: 1,
              duration_ms: 12,
              summary: {},
              error_code: null,
              timestamp: "2026-12-24T10:00:00Z",
            },
          ],
        },
        audit_output: {
          recommendations: [
            {
              opportunity_id: "o1",
              authenticity_status: "VERIFIED",
              eligibility_status: "PASS",
              funding_status: "PAID_REMOTE",
              advisory_bucket: "QUALIFIES_FOR_PREPARATION",
              submission_triggered: false,
            },
          ],
          auto_submit_disabled_verified: true,
          external_outreach_disabled_verified: true,
        },
      },
    };

    triggerRunMock.mockResolvedValueOnce(completedJob);
    listJobsMock.mockResolvedValueOnce([]).mockResolvedValueOnce([completedJob]);

    render(<AutomationCenterView />);
    expect(await screen.findByText(/LOCKED OFF/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /trigger pipeline run/i }));

    await waitFor(() => {
      expect(triggerRunMock).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/quarantined 1 untrusted external directive/i)).toBeInTheDocument();
      expect(screen.getByText(/auto-submit disabled verified/i)).toBeInTheDocument();
    });
  });
});

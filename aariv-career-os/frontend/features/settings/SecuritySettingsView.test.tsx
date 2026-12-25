import React from "react";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SecuritySettingsView } from "./SecuritySettingsView";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
}));

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({
    session: { session_id: "s1", expires_at: "2026-12-25T00:00:00Z", active_sessions_count: 1 },
    logoutAll: vi.fn(),
  }),
}));

const getPolicyMock = vi.fn();
const listAuditLogsMock = vi.fn();
const readinessAuditMock = vi.fn();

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
    listAuditLogs: (...args: unknown[]) => listAuditLogsMock(...args),
    readinessAudit: (...args: unknown[]) => readinessAuditMock(...args),
    pauseAutomation: vi.fn(),
    updatePolicy: vi.fn(),
    exportAccountData: vi.fn(),
    deleteAccount: vi.fn(),
  },
}));

describe("SecuritySettingsView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getPolicyMock.mockResolvedValue({
      id: "pol-1",
      policy_version: 1,
      automation_enabled: false,
      auto_submit_enabled: false,
      allowed_opportunity_categories: [],
      funding_rules: {},
      allowed_submission_conditions: {},
      exception_rules: [],
      active: true,
      updated_at: "2026-12-24T00:00:00Z",
    });
    listAuditLogsMock.mockResolvedValue([]);
    readinessAuditMock.mockResolvedValue({
      overall_status: "WARNING",
      deployment_environment: "development",
      alembic_revision: "4fac73251cb5",
      expected_alembic_head: "4fac73251cb5",
      last_successful_backup_at: "2026-12-24T18:42:44Z",
      last_successful_restore_test_at: "2026-12-24T18:42:49Z",
      real_portal_submission_enabled: false,
      outbound_email_enabled: false,
      checks: [
        {
          key: "database_health",
          label: "PostgreSQL & pgvector Health",
          status: "PASS",
          detail: "PostgreSQL connected and pgvector extension active.",
        },
        {
          key: "gmail_integration",
          label: "Gmail Integration (Read-Only)",
          status: "NOT_CONFIGURED",
          detail: "Read-only Gmail OAuth credentials not configured yet.",
        },
      ],
      evaluated_at: "2026-12-24T18:45:00Z",
    });
  });

  it("renders honest live Production Readiness statuses without faking PASS for unconfigured integrations", async () => {
    render(<SecuritySettingsView />);

    expect(await screen.findByText(/RELEASE STATUS: WARNING/i)).toBeInTheDocument();
    expect(screen.getByText("PostgreSQL & pgvector Health")).toBeInTheDocument();
    expect(screen.getByText("NOT_CONFIGURED")).toBeInTheDocument();
    expect(screen.getByText("2026-12-24T18:42:49Z")).toBeInTheDocument();
  });
});

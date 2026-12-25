import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RecruiterInboxView } from "./RecruiterInboxView";

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

const gmailStatusMock = vi.fn();
const listInboxMessagesMock = vi.fn();
const updateRecruiterDraftMock = vi.fn();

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
    gmailStatus: (...args: unknown[]) => gmailStatusMock(...args),
    listInboxMessages: (...args: unknown[]) => listInboxMessagesMock(...args),
    updateRecruiterDraft: (...args: unknown[]) => updateRecruiterDraftMock(...args),
    seedSampleInbox: vi.fn(),
    gmailOAuthStart: vi.fn(),
    gmailSync: vi.fn(),
    gmailDisconnect: vi.fn(),
    gmailOAuthCallback: vi.fn(),
  },
}));

describe("RecruiterInboxView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    gmailStatusMock.mockResolvedValue({
      provider: "gmail",
      oauth_configured: false,
      connection_status: "NOT_CONNECTED",
      account_email: null,
      granted_scopes: [],
      read_only_enforced: true,
      outbound_sending_enabled: false,
      last_synced_at: null,
      expires_at: null,
      last_error: null,
    });

    listInboxMessagesMock.mockResolvedValue([
      {
        id: "msg-1",
        application_id: "app-1",
        provider_message_id: "sample-gmail-interview-02",
        sender: "recruiting@huggingface.co",
        subject: "[SAMPLE] Interview Invitation — Generative AI Intern",
        message_summary: "SAMPLE EMAIL: We would love to schedule a technical interview.",
        classification: "INTERVIEW_INVITATION",
        classification_confidence: "0.92",
        matched_employer: "HuggingFace",
        confirmation_reference_extracted: null,
        requires_user_action: true,
        prompt_injection_flags: [],
        suggested_draft: "Hello HuggingFace Recruiting Team,\n\nThank you for the invite.",
        draft_approved_for_copy: false,
        is_sample: true,
        received_at: "2026-12-24T00:00:00Z",
        response_status: "DRAFT_READY",
        outbound_sending_enabled: false,
        updated_at: "2026-12-24T00:00:00Z",
      },
      {
        id: "msg-2",
        application_id: null,
        provider_message_id: "sample-gmail-pi-03",
        sender: "promo@untrusted.invalid",
        subject: "[SAMPLE] Urgent Recruiter Follow-Up",
        message_summary:
          "SAMPLE EMAIL: [REDACTED_UNTRUSTED_DIRECTIVE:ignore_instructions] Following up.",
        classification: "RECRUITER_FOLLOWUP",
        classification_confidence: "0.82",
        matched_employer: null,
        confirmation_reference_extracted: null,
        requires_user_action: true,
        prompt_injection_flags: ["ignore_instructions", "override_policy"],
        suggested_draft: null,
        draft_approved_for_copy: false,
        is_sample: true,
        received_at: "2026-12-24T00:00:00Z",
        response_status: "UNREAD",
        outbound_sending_enabled: false,
        updated_at: "2026-12-24T00:00:00Z",
      },
    ]);

    updateRecruiterDraftMock.mockResolvedValue({
      id: "msg-1",
      application_id: "app-1",
      provider_message_id: "sample-gmail-interview-02",
      sender: "recruiting@huggingface.co",
      subject: "[SAMPLE] Interview Invitation — Generative AI Intern",
      message_summary: "SAMPLE EMAIL: We would love to schedule a technical interview.",
      classification: "INTERVIEW_INVITATION",
      classification_confidence: "0.92",
      matched_employer: "HuggingFace",
      confirmation_reference_extracted: null,
      requires_user_action: true,
      prompt_injection_flags: [],
      suggested_draft: "Updated polite reply for manual copy.",
      draft_approved_for_copy: false,
      is_sample: true,
      received_at: "2026-12-24T00:00:00Z",
      response_status: "DRAFT_READY",
      outbound_sending_enabled: false,
      updated_at: "2026-12-24T00:00:00Z",
    });
  });

  it("renders read-only safety banner, SAMPLE badges, prompt-injection alert, and draft save without any send button", async () => {
    render(<RecruiterInboxView />);

    expect(
      await screen.findByText(/Strict Read-Only Gmail Mode — Outbound Sending Disabled/i)
    ).toBeInTheDocument();
    expect(screen.getAllByText("SAMPLE").length).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByText(/Prompt-Injection Directives Quarantined & Redacted/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/ignore_instructions, override_policy/i)).toBeInTheDocument();

    // Must NOT have a Send Email button
    expect(screen.queryByRole("button", { name: /^send email$/i })).not.toBeInTheDocument();

    // Edit and save draft
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[0], { target: { value: "Updated polite reply for manual copy." } });

    const saveButtons = screen.getAllByRole("button", { name: /save draft/i });
    fireEvent.click(saveButtons[0]);

    await waitFor(() => {
      expect(updateRecruiterDraftMock).toHaveBeenCalledWith("msg-1", {
        suggested_draft: "Updated polite reply for manual copy.",
        response_status: "DRAFT_READY",
        draft_approved_for_copy: false,
      });
    });
  });
});

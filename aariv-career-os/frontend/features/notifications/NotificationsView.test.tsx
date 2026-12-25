import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationsView } from "./NotificationsView";

vi.mock("@/components/AppShell", () => ({
  AppShell: ({ title, children }: { title: string; children: React.ReactNode }) => (
    <div>
      <h1>{title}</h1>
      {children}
    </div>
  ),
}));

const notificationStatusMock = vi.fn();
const listDevicesMock = vi.fn();
const listNotificationsMock = vi.fn();
const registerDeviceMock = vi.fn();
const retryNotificationMock = vi.fn();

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
    notificationStatus: (...args: unknown[]) => notificationStatusMock(...args),
    listDevices: (...args: unknown[]) => listDevicesMock(...args),
    listNotifications: (...args: unknown[]) => listNotificationsMock(...args),
    registerDevice: (...args: unknown[]) => registerDeviceMock(...args),
    updateDevicePreferences: vi.fn(),
    revokeDevice: vi.fn(),
    markNotificationRead: vi.fn(),
    markAllNotificationsRead: vi.fn(),
    retryNotification: (...args: unknown[]) => retryNotificationMock(...args),
    sendTestPush: vi.fn(),
    scanProactiveAlerts: vi.fn(),
  },
}));

describe("NotificationsView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    notificationStatusMock.mockResolvedValue({
      fcm_configured: false,
      vapid_public_key_configured: false,
      fcm_project_id_configured: false,
      active_devices_count: 1,
      unread_count: 1,
      failed_count: 1,
      pwa_only_channel: true,
      lock_screen_privacy_enforced: true,
      authorization_mutation_allowed: false,
      outbound_email_enabled: false,
      real_portal_submission_enabled: false,
      setup_guide_path: "docs/FIREBASE_FCM_SETUP.md",
    });

    listDevicesMock.mockResolvedValue([
      {
        id: "dev-1",
        platform: "android_pwa",
        token_fingerprint: "fcm_12345678...abcd",
        device_label: "Pixel 8 Chrome PWA",
        active: true,
        preferences: {
          new_opportunity: true,
          application_submitted: true,
          action_required: true,
          approval_required: true,
          recruiter_reply: true,
          interview_invitation: true,
          assessment_invite: true,
          offer_selection: true,
          deadline_reminder: true,
          automation_error: true,
          lock_screen_redact_employer: true,
        },
        last_used_at: null,
        last_error: null,
        created_at: "2026-12-24T00:00:00Z",
        updated_at: "2026-12-24T00:00:00Z",
      },
    ]);

    listNotificationsMock.mockResolvedValue([
      {
        id: "notif-1",
        notification_type: "INTERVIEW_INVITATION",
        title: "Interview invitation detected in Recruiter Inbox",
        message: "Open Recruiter Inbox to review sanitized details.",
        push_title: "Interview Alert",
        push_body: "New interview invitation received. Open AARIV Career OS to review details.",
        deep_link: "/inbox?message=msg-42",
        resource_type: "recruiter_message",
        resource_id: "msg-42",
        delivery_status: "FAILED",
        delivery_attempts: 1,
        last_delivery_error: "FCM HTTP 503: Temporary backend error",
        provider_message_id: null,
        is_sample: false,
        sent_at: null,
        read_at: null,
        created_at: "2026-12-24T00:00:00Z",
      },
    ]);

    retryNotificationMock.mockResolvedValue({
      id: "notif-1",
      notification_type: "INTERVIEW_INVITATION",
      title: "Interview invitation detected in Recruiter Inbox",
      message: "Open Recruiter Inbox to review sanitized details.",
      push_title: "Interview Alert",
      push_body: "New interview invitation received. Open AARIV Career OS to review details.",
      deep_link: "/inbox?message=msg-42",
      resource_type: "recruiter_message",
      resource_id: "msg-42",
      delivery_status: "DELIVERED",
      delivery_attempts: 2,
      last_delivery_error: null,
      provider_message_id: "projects/test/messages/1",
      is_sample: false,
      sent_at: "2026-12-24T00:05:00Z",
      read_at: null,
      created_at: "2026-12-24T00:00:00Z",
    });
  });

  it("renders lock-screen privacy banner, masked device token, deep link, failure diagnostics, and retry action", async () => {
    render(<NotificationsView />);

    expect(
      await screen.findByText(/Android PWA \+ FCM Only — Lock-Screen Privacy Enforced/i)
    ).toBeInTheDocument();
    expect(screen.getByText("fcm_12345678...abcd")).toBeInTheDocument();
    expect(screen.getByText(/FCM HTTP 503: Temporary backend error/i)).toBeInTheDocument();

    const openLink = screen.getByRole("link", { name: /open record/i });
    expect(openLink).toHaveAttribute("href", "/inbox?message=msg-42");

    const retryBtn = screen.getByRole("button", { name: /retry push/i });
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(retryNotificationMock).toHaveBeenCalledWith("notif-1");
    });
  });
});

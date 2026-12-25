import type {
  ApplicationPreparation,
  AuditLog,
  AuthResponse,
  AuthorizationPolicy,
  AutomationJob,
  CareerProfile,
  CareerProfileUpdatePayload,
  Certification,
  DashboardSummary,
  DeviceTokenItem,
  EligibilityAssessment,
  EvidenceItem,
  FullCareerProfileResponse,
  FundingAssessment,
  FundingCalculationInput,
  FundingCalculationResult,
  GmailConnectionStatus,
  GmailOAuthStartResponse,
  InboxSyncResponse,
  NotificationEventType,
  NotificationItem,
  NotificationPreferences,
  NotificationSystemStatus,
  Opportunity,
  OpportunityIngestResponse,
  OpportunityListResponse,
  OpportunitySource,
  ProactiveScanResponse,
  ProductionReadinessAudit,
  Project,
  ReadinessResponse,
  RecruiterMessage,
  RecruiterResponseStatus,
  ResumeDetail,
  ResumeSummary,
  ResumeUploadResponse,
  Skill,
} from "@/types/api";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
  });

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    const detail =
      (payload && typeof payload.detail === "string" && payload.detail) ||
      `Request failed (${response.status})`;
    throw new ApiError(response.status, detail);
  }

  return payload as T;
}

async function requestFormData<T>(path: string, method: "POST" | "PUT", formData: FormData): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    method,
    credentials: "include",
    body: formData,
  });

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const payload = isJson ? await response.json() : null;

  if (!response.ok) {
    const detail =
      (payload && typeof payload.detail === "string" && payload.detail) ||
      `Upload failed (${response.status})`;
    throw new ApiError(response.status, detail);
  }

  return payload as T;
}

export const api = {
  healthReady: () => request<ReadinessResponse>("/health/ready"),

  register: (body: { email: string; password: string; full_name: string }) =>
    request<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  login: (body: { email: string; password: string }) =>
    request<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  me: () => request<AuthResponse>("/auth/me"),

  logout: () => request<{ message: string }>("/auth/logout", { method: "POST" }),

  logoutAll: () => request<{ message: string }>("/auth/logout-all", { method: "POST" }),

  dashboardSummary: () => request<DashboardSummary>("/dashboard/summary"),

  getProfile: () => request<FullCareerProfileResponse>("/profile"),

  updateProfile: (body: CareerProfileUpdatePayload) =>
    request<CareerProfile>("/profile", {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  profileVersions: () => request<CareerProfile[]>("/profile/versions"),

  addSkill: (body: {
    skill_name: string;
    category: string;
    proficiency: Skill["proficiency"];
    evidence_url?: string | null;
    verified: boolean;
  }) =>
    request<Skill>("/profile/skills", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteSkill: (id: string) =>
    request<{ message: string }>(`/profile/skills/${id}`, { method: "DELETE" }),

  addProject: (body: {
    project_name: string;
    description: string;
    technologies: string[];
    repository_url?: string | null;
    portfolio_url?: string | null;
    evidence_status: Project["evidence_status"];
  }) =>
    request<Project>("/profile/projects", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteProject: (id: string) =>
    request<{ message: string }>(`/profile/projects/${id}`, { method: "DELETE" }),

  addCertification: (body: {
    title: string;
    issuer: string;
    issued_date?: string | null;
    credential_url?: string | null;
    verified: boolean;
  }) =>
    request<Certification>("/profile/certifications", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteCertification: (id: string) =>
    request<{ message: string }>(`/profile/certifications/${id}`, { method: "DELETE" }),

  getPolicy: () => request<AuthorizationPolicy>("/policy"),

  updatePolicy: (body: {
    automation_enabled: boolean;
    auto_submit_enabled: boolean;
    allowed_opportunity_categories: string[];
  }) =>
    request<AuthorizationPolicy>("/policy", {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  pauseAutomation: () => request<AuthorizationPolicy>("/policy/pause", { method: "POST" }),

  listAuditLogs: (limit = 50) => request<AuditLog[]>(`/audit-logs?limit=${limit}`),

  exportAccountData: () => request<Record<string, unknown>>("/account/export"),

  deleteAccount: (confirm_phrase: string) =>
    request<{ message: string }>("/account", {
      method: "DELETE",
      body: JSON.stringify({ confirm_phrase }),
    }),

  // Phase 2: Sources & Opportunities
  listSources: () => request<OpportunitySource[]>("/sources"),

  createSource: (body: {
    name: string;
    source_type: string;
    base_url: string;
    trust_tier: string;
    automation_permitted: boolean;
  }) =>
    request<OpportunitySource>("/sources", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteSource: (id: string) =>
    request<{ message: string }>(`/sources/${id}`, { method: "DELETE" }),

  listOpportunities: (params: Record<string, string | boolean | undefined> = {}) => {
    const qs = new URLSearchParams();
    for (const [key, val] of Object.entries(params)) {
      if (val !== undefined && val !== "" && val !== false) {
        qs.set(key, String(val));
      } else if (key === "include_samples" && val === false) {
        qs.set(key, "false");
      }
    }
    const query = qs.toString();
    return request<OpportunityListResponse>(`/opportunities${query ? `?${query}` : ""}`);
  },

  createOpportunity: (body: {
    employer_name: string;
    title: string;
    description: string;
    official_url: string;
    application_url: string;
    location: string;
    country: string | null;
    work_mode: "remote" | "hybrid" | "onsite";
    internship_type: string;
    stipend_amount?: string | null;
    stipend_currency?: string | null;
    deadline?: string | null;
    is_sample?: boolean;
    requirements?: { requirement_type: string; requirement_text: string; required_value?: string | null }[];
  }) =>
    request<OpportunityIngestResponse>("/opportunities", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  seedSampleOpportunities: () =>
    request<OpportunityListResponse>("/opportunities/seed-samples", { method: "POST" }),

  verifyOpportunity: (id: string, body: { manual_override_status?: string | null; notes?: string | null } = {}) =>
    request<Opportunity>(`/opportunities/${id}/verify`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteOpportunity: (id: string) =>
    request<{ message: string }>(`/opportunities/${id}`, { method: "DELETE" }),

  // Phase 3: Eligibility & Funding Engines
  evaluateEligibility: (opportunityId: string, requireConfirmedCgpa = false) =>
    request<EligibilityAssessment>(`/opportunities/${opportunityId}/evaluate-eligibility`, {
      method: "POST",
      body: JSON.stringify({ require_confirmed_cgpa: requireConfirmedCgpa }),
    }),

  eligibilityHistory: (opportunityId: string) =>
    request<EligibilityAssessment[]>(`/opportunities/${opportunityId}/eligibility-history`),

  evaluateFunding: (opportunityId: string, body?: FundingCalculationInput) =>
    request<FundingAssessment>(`/opportunities/${opportunityId}/evaluate-funding`, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    }),

  fundingHistory: (opportunityId: string) =>
    request<FundingAssessment[]>(`/opportunities/${opportunityId}/funding-history`),

  calculateFunding: (body: FundingCalculationInput) =>
    request<FundingCalculationResult>("/funding/calculate", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Phase 4: LangGraph Automation Orchestration
  listAutomationJobs: (limit = 30) => request<AutomationJob[]>(`/automation/jobs?limit=${limit}`),

  triggerDiscoveryRun: (body: {
    mode: "fixture_safe" | "registered_sources";
    max_items?: number;
    require_confirmed_cgpa?: boolean;
    idempotency_key?: string | null;
    max_retries?: number;
    timeout_seconds?: number;
  }) =>
    request<AutomationJob>("/automation/runs/discovery", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  resumeAutomationJob: (jobId: string) =>
    request<AutomationJob>(`/automation/runs/${jobId}/resume`, {
      method: "POST",
    }),

  analyzeOpportunity: (opportunityId: string, requireConfirmedCgpa = false) =>
    request<AutomationJob>(`/automation/analyze/${opportunityId}`, {
      method: "POST",
      body: JSON.stringify({ require_confirmed_cgpa: requireConfirmedCgpa }),
    }),

  // Phase 5: Resume Library & Evidence Registry
  listResumes: () => request<ResumeSummary[]>("/resumes"),

  uploadResume: (file: File, label?: string) => {
    const formData = new FormData();
    formData.append("file", file);
    if (label && label.trim()) {
      formData.append("label", label.trim());
    }
    return requestFormData<ResumeUploadResponse>("/resumes", "POST", formData);
  },

  getResumeDetail: (resumeId: string) => request<ResumeDetail>(`/resumes/${resumeId}`),

  extractResume: (resumeId: string) =>
    request<ResumeDetail>(`/resumes/${resumeId}/extract`, { method: "POST" }),

  activateResume: (resumeId: string, approved?: boolean) =>
    request<ResumeDetail>(`/resumes/${resumeId}/activate`, {
      method: "POST",
      body: JSON.stringify({ approved }),
    }),

  replaceResume: (resumeId: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return requestFormData<ResumeDetail>(`/resumes/${resumeId}/replace`, "PUT", formData);
  },

  deleteResume: (resumeId: string) =>
    request<{ message: string }>(`/resumes/${resumeId}`, { method: "DELETE" }),

  listEvidence: () => request<EvidenceItem[]>("/evidence"),

  // Phase 5: Application Preparation Workspace
  listPreparations: () => request<ApplicationPreparation[]>("/preparations"),

  createPreparation: (body: { opportunity_id: string; resume_id?: string | null }) =>
    request<ApplicationPreparation>("/preparations", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  extractQuestions: (
    applicationId: string,
    body: {
      questions?: {
        question: string;
        question_type: string;
        is_required: boolean;
        constraints?: {
          max_words?: number | null;
          max_chars?: number | null;
          requires_personal_confirmation?: boolean;
        };
      }[];
      include_standard_opportunity_questions?: boolean;
    }
  ) =>
    request<ApplicationPreparation>(`/preparations/${applicationId}/questions`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  generateDrafts: (applicationId: string) =>
    request<ApplicationPreparation>(`/preparations/${applicationId}/draft`, { method: "POST" }),

  editDraftAnswer: (
    applicationId: string,
    answerId: string,
    body: { answer: string; mark_reviewed?: boolean }
  ) =>
    request<ApplicationPreparation>(`/preparations/${applicationId}/answers/${answerId}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  validatePreparation: (applicationId: string) =>
    request<ApplicationPreparation>(`/preparations/${applicationId}/validate`, { method: "POST" }),

  reviewPreparation: (
    applicationId: string,
    body: { approve_for_preparation: boolean; review_notes?: string }
  ) =>
    request<ApplicationPreparation>(`/preparations/${applicationId}/review`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  updateApplicationTracking: (
    applicationId: string,
    body: { status: string; note?: string | null; confirmation_reference?: string | null }
  ) =>
    request<ApplicationPreparation>(`/preparations/${applicationId}/tracking`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  // Phase 7: Read-Only Gmail Integration & Recruiter Inbox (Outbound Sending Strictly Disabled)
  gmailStatus: () => request<GmailConnectionStatus>("/integrations/gmail/status"),

  gmailOAuthStart: () =>
    request<GmailOAuthStartResponse>("/integrations/gmail/oauth/start", { method: "POST" }),

  gmailOAuthCallback: (body: { code: string; state: string }) =>
    request<GmailConnectionStatus>("/integrations/gmail/callback", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  gmailDisconnect: () =>
    request<GmailConnectionStatus>("/integrations/gmail/disconnect", { method: "POST" }),

  gmailSync: (maxResults = 10) =>
    request<InboxSyncResponse>(`/integrations/gmail/sync?max_results=${maxResults}`, {
      method: "POST",
    }),

  listInboxMessages: (params?: {
    classification?: string;
    action_required_only?: boolean;
    include_samples?: boolean;
  }) => {
    const qs = new URLSearchParams();
    if (params?.classification) qs.set("classification", params.classification);
    if (params?.action_required_only) qs.set("action_required_only", "true");
    if (params?.include_samples === false) qs.set("include_samples", "false");
    const query = qs.toString();
    return request<RecruiterMessage[]>(`/inbox/messages${query ? `?${query}` : ""}`);
  },

  seedSampleInbox: () => request<InboxSyncResponse>("/inbox/seed-samples", { method: "POST" }),

  updateRecruiterDraft: (
    messageId: string,
    body: {
      suggested_draft: string;
      response_status: RecruiterResponseStatus;
      draft_approved_for_copy: boolean;
    }
  ) =>
    request<RecruiterMessage>(`/inbox/messages/${messageId}/draft`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  // Phase 8: Android PWA + Firebase Cloud Messaging Notifications
  notificationStatus: () => request<NotificationSystemStatus>("/notifications/status"),

  listDevices: () => request<DeviceTokenItem[]>("/notifications/devices"),

  registerDevice: (body: {
    fcm_token: string;
    platform: "android_pwa" | "web_pwa" | "android";
    device_label?: string;
    preferences?: Partial<NotificationPreferences>;
  }) =>
    request<DeviceTokenItem>("/notifications/devices", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  updateDevicePreferences: (
    deviceId: string,
    body: {
      device_label?: string | null;
      active?: boolean;
      preferences: NotificationPreferences;
    }
  ) =>
    request<DeviceTokenItem>(`/notifications/devices/${deviceId}/preferences`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  revokeDevice: (deviceId: string) =>
    request<{ message: string }>(`/notifications/devices/${deviceId}`, { method: "DELETE" }),

  listNotifications: (params?: {
    unread_only?: boolean;
    notification_type?: string;
    delivery_status?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.unread_only) qs.set("unread_only", "true");
    if (params?.notification_type) qs.set("notification_type", params.notification_type);
    if (params?.delivery_status) qs.set("delivery_status", params.delivery_status);
    const query = qs.toString();
    return request<NotificationItem[]>(`/notifications${query ? `?${query}` : ""}`);
  },

  markNotificationRead: (notificationId: string) =>
    request<NotificationItem>(`/notifications/${notificationId}/read`, { method: "POST" }),

  markAllNotificationsRead: () =>
    request<{ marked_read_count: number }>("/notifications/read-all", { method: "POST" }),

  retryNotification: (notificationId: string) =>
    request<NotificationItem>(`/notifications/${notificationId}/retry`, { method: "POST" }),

  sendTestPush: (body: {
    event_type: NotificationEventType;
    employer_name?: string;
    deep_link?: string;
  }) =>
    request<NotificationItem>("/notifications/test-push", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  scanProactiveAlerts: () =>
    request<ProactiveScanResponse>("/notifications/scan-deadlines", { method: "POST" }),

  // Phase 9: Production Readiness Audit
  readinessAudit: () => request<ProductionReadinessAudit>("/system/readiness-audit"),
};

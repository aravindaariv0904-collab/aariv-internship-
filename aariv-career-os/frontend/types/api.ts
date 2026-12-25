export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface SessionInfo {
  session_id: string;
  expires_at: string;
  active_sessions_count: number;
}

export interface AuthResponse {
  user: User;
  session: SessionInfo;
}

export interface CareerProfile {
  id: string;
  user_id: string;
  profile_version: number;
  is_current: boolean;
  degree: string;
  discipline: string;
  specialization: string | null;
  institution: string;
  country: string;
  graduation_year: number;
  cgpa: string | null;
  cgpa_scale: string;
  cgpa_last_confirmed_at: string | null;
  current_academic_year: string | null;
  semester: string | null;
  availability_window: string | null;
  preferred_internship_duration: string | null;
  work_authorization: string | null;
  nationality: string | null;
  preferred_roles: string[];
  preferred_locations: string[];
  remote_preference: "remote_only" | "remote_first" | "hybrid_ok" | "onsite_ok";
  primary_language: string | null;
  dsa_language: string | null;
  technical_interests: string[];
  portfolio_url: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  city: string | null;
  change_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface CareerProfileUpdatePayload {
  degree: string;
  discipline: string;
  specialization: string | null;
  institution: string;
  country: string;
  graduation_year: number;
  cgpa: string | null;
  cgpa_scale: string;
  confirm_cgpa_current: boolean;
  current_academic_year: string | null;
  semester: string | null;
  availability_window: string | null;
  preferred_internship_duration: string | null;
  work_authorization: string | null;
  nationality: string | null;
  preferred_roles: string[];
  preferred_locations: string[];
  remote_preference: "remote_only" | "remote_first" | "hybrid_ok" | "onsite_ok";
  primary_language: string | null;
  dsa_language: string | null;
  technical_interests: string[];
  portfolio_url: string | null;
  github_url: string | null;
  linkedin_url: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  city: string | null;
  change_note: string | null;
}

export interface Skill {
  id: string;
  skill_name: string;
  category: string;
  proficiency: "beginner" | "intermediate" | "advanced" | "expert";
  evidence_url: string | null;
  verified: boolean;
  updated_at: string;
}

export interface Project {
  id: string;
  project_name: string;
  description: string;
  technologies: string[];
  repository_url: string | null;
  portfolio_url: string | null;
  evidence_status: "verified" | "unverified" | "draft";
  updated_at: string;
}

export interface Certification {
  id: string;
  title: string;
  issuer: string;
  issued_date: string | null;
  credential_url: string | null;
  verified: boolean;
  updated_at: string;
}

export interface FullCareerProfileResponse {
  profile: CareerProfile;
  total_versions: number;
  skills: Skill[];
  projects: Project[];
  certifications: Certification[];
}

export interface AuthorizationPolicy {
  id: string;
  policy_version: number;
  automation_enabled: boolean;
  auto_submit_enabled: boolean;
  allowed_opportunity_categories: string[];
  funding_rules: Record<string, boolean>;
  allowed_submission_conditions: Record<string, boolean>;
  exception_rules: string[];
  active: boolean;
  updated_at: string;
}

export interface AuditLog {
  id: string;
  actor_type: string;
  actor_id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  details: Record<string, unknown>;
  correlation_id: string;
  timestamp: string;
}

export interface DashboardSummary {
  metrics: {
    total_opportunities: number;
    verified_opportunities: number;
    eligible_opportunities: number;
    applications_submitted: number;
    applications_awaiting_response: number;
    interviews: number;
    offers: number;
    rejections: number;
    upcoming_deadlines_7d: number;
  };
  automation: {
    automation_enabled: boolean;
    auto_submit_enabled: boolean;
    last_successful_discovery_at: string | null;
    failed_jobs_count: number;
    active_retry_jobs_count: number;
    free_tier_notice: string;
  };
  profile_version: number | null;
  cgpa_last_confirmed_at: string | null;
  recent_activity: AuditLog[];
}

export interface ReadinessResponse {
  status: string;
  database_connected: boolean;
  pgvector_available: boolean;
  alembic_revision: string | null;
  timestamp: string;
}

export interface OpportunitySource {
  id: string;
  name: string;
  source_type: string;
  base_url: string;
  trust_tier: string;
  automation_permitted: boolean;
  active: boolean;
  last_checked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface OpportunityRequirement {
  id: string;
  requirement_type: string;
  requirement_text: string;
  required_value: string | null;
  verification_status: string;
  evidence: string | null;
}

export interface OpportunitySummaryAssessment {
  eligibility_status: "PASS" | "FAIL" | "UNKNOWN" | null;
  eligibility_score: string | null;
  funding_status: string | null;
  priority_rank: number | null;
  net_benefit: string | null;
  funding_currency: string | null;
}

export interface Opportunity {
  id: string;
  source_id: string | null;
  employer_name: string;
  title: string;
  description: string;
  official_url: string;
  application_url: string;
  application_url_verified: boolean;
  location: string;
  country: string | null;
  work_mode: "remote" | "hybrid" | "onsite";
  internship_type: string;
  stipend_amount: string | null;
  stipend_currency: string | null;
  deadline: string | null;
  source_type: string;
  authenticity_status: "VERIFIED" | "UNVERIFIED" | "SUSPICIOUS" | "REJECTED";
  authenticity_notes: string | null;
  is_sample: boolean;
  dedupe_fingerprint: string;
  raw_metadata: Record<string, unknown>;
  discovered_at: string;
  last_verified_at: string | null;
  requirements: OpportunityRequirement[];
  latest_assessment: OpportunitySummaryAssessment | null;
}

export interface OpportunityListResponse {
  total: number;
  items: Opportunity[];
}

export interface OpportunityIngestResponse {
  opportunity: Opportunity;
  duplicate_merged: boolean;
  message: string;
}

export interface CriterionEvaluation {
  criterion: string;
  status: "PASS" | "FAIL" | "UNKNOWN";
  material: boolean;
  required: string | null;
  observed: string | null;
  evidence: string;
}

export interface EligibilityAssessment {
  id: string;
  opportunity_id: string;
  user_id: string;
  profile_version: number;
  overall_status: "PASS" | "FAIL" | "UNKNOWN";
  score: string;
  criteria: CriterionEvaluation[];
  missing_information: string[];
  blocking_reasons: string[];
  assessed_at: string;
}

export interface FundingCalculationInput {
  currency: string;
  work_mode: "remote" | "hybrid" | "onsite";
  country: string;
  internship_type: "private" | "government" | "aicte" | "public_sector" | "research" | "startup";
  stipend_is_confirmed: boolean;
  confirmed_stipend: string;
  confirmed_travel_support: string;
  confirmed_accommodation_support: string;
  other_confirmed_support: string;
  flight_cost: string;
  visa_cost: string;
  insurance_cost: string;
  accommodation_cost: string;
  food_cost: string;
  local_transport_cost: string;
  other_mandatory_cost: string;
  travel_coverage_confirmed: boolean;
  accommodation_coverage_confirmed: boolean;
  location_matches_preference: boolean;
  funding_source_note?: string | null;
  unverified_assumptions?: string[];
}

export interface FundingCalculationResult {
  currency: string;
  total_confirmed_support: string;
  unavoidable_expenses: string;
  net_financial_benefit: string;
  funding_status: string;
  priority_rank: number | null;
  policy_action: string;
  requires_explicit_approval: boolean;
  excluded: boolean;
  assumptions: string[];
  reasoning: string;
}

export interface FundingAssessment {
  id: string;
  opportunity_id: string;
  currency: string;
  stipend_total: string;
  travel_support: string;
  accommodation_support: string;
  other_support: string;
  visa_cost: string;
  insurance_cost: string;
  travel_cost: string;
  living_cost: string;
  other_cost: string;
  net_benefit: string;
  funding_status: string;
  priority_rank: number | null;
  policy_action: string;
  requires_explicit_approval: boolean;
  excluded: boolean;
  assumptions: string[];
  reasoning: string;
  assessed_at: string;
}

export interface AgentStepTrace {
  stage: "discovery" | "verification" | "eligibility" | "funding" | "audit";
  agent_name: string;
  status: "COMPLETED" | "FAILED" | "SKIPPED_FROM_CHECKPOINT" | "PAUSED";
  attempts: number;
  duration_ms: number;
  summary: Record<string, unknown>;
  error_code: string | null;
  timestamp: string;
}

export interface AutomationJob {
  id: string;
  user_id: string;
  job_type: string;
  status: string;
  scheduled_at: string;
  started_at: string | null;
  completed_at: string | null;
  retry_count: number;
  error_code: string | null;
  summary: {
    mode?: string;
    idempotency_key?: string | null;
    message?: string;
    error_message?: string;
    auto_submit_disabled?: boolean;
    checkpoint?: {
      last_completed_stage: string | null;
      prompt_injection_warnings: number;
      traces: AgentStepTrace[];
    };
    audit_output?: {
      recommendations: {
        opportunity_id: string;
        authenticity_status: string;
        eligibility_status: string;
        funding_status: string;
        advisory_bucket: string;
        submission_triggered: boolean;
      }[];
      auto_submit_disabled_verified: boolean;
      external_outreach_disabled_verified: boolean;
    };
  };
}

export interface ExtractedPageSummary {
  page_number: number;
  char_count: number;
  text_preview: string;
}

export interface ResumeSummary {
  id: string;
  label: string;
  original_filename: string;
  file_hash: string;
  file_size_bytes: number;
  mime_type: string;
  version: number;
  is_active: boolean;
  approved: boolean;
  page_count: number | null;
  extraction_status: string;
  extraction_quality: string | null;
  extraction_error: string | null;
  pdf_metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ResumeDetail extends ResumeSummary {
  pages: ExtractedPageSummary[];
  ocr_available: boolean;
  ocr_note: string;
}

export interface ResumeUploadResponse {
  resume: ResumeDetail;
  duplicate_detected: boolean;
  message: string;
}

export interface EvidenceItem {
  id: string;
  claim_text: string;
  category: string;
  source_type: "profile" | "resume" | "user_input";
  source_reference_id: string | null;
  source_field_or_page: string | null;
  verification_status: "USER_CONFIRMED" | "RESUME_EXTRACTED" | "UNVERIFIED" | "MISSING";
  created_at: string;
  updated_at: string;
}

export interface ResumeOpportunityMatch {
  opportunity_id: string;
  resume_id: string | null;
  eligibility_authority_status: "PASS" | "FAIL" | "UNKNOWN";
  supported_skills: string[];
  missing_skills: string[];
  relevant_projects: string[];
  relevant_certifications: string[];
  experience_gaps: string[];
  education_compatibility: string;
  resume_extraction_limitations: string[];
  advisory_note: string;
}

export interface ApplicationAnswer {
  id: string;
  question: string;
  question_type: string;
  is_required: boolean;
  constraints_json: {
    max_words?: number | null;
    max_chars?: number | null;
    options?: string[];
    requires_personal_confirmation?: boolean;
  };
  answer: string;
  answer_source: string;
  supporting_evidence_ids: string[];
  draft_status: "DRAFT_READY" | "USER_INPUT_REQUIRED" | "INSUFFICIENT_EVIDENCE" | "NEEDS_REVIEW" | "BLOCKED";
  user_review_status: "PENDING" | "EDITED" | "APPROVED" | "REJECTED";
  missing_information: string[];
  validation_errors: string[];
  verification_status: string;
  approved_at: string | null;
  updated_at: string;
}

export interface ApplicationEvent {
  id: string;
  event_type: string;
  event_details: Record<string, unknown>;
  created_at: string;
}

export interface ApplicationPreparation {
  id: string;
  opportunity_id: string;
  opportunity_title: string;
  employer_name: string;
  resume_id: string | null;
  resume: ResumeSummary | null;
  status: string;
  preparation_status: string;
  approved_for_preparation_at: string | null;
  submitted_at?: string | null;
  confirmation_reference?: string | null;
  confirmation_evidence?: Record<string, unknown>;
  submission_enabled: false;
  review_checklist: {
    resume_selected?: boolean;
    resume_text_extracted?: boolean;
    questions_count?: number;
    blocked_count?: number;
    user_input_required_count?: number;
    needs_review_count?: number;
    all_answers_valid?: boolean;
    approved_for_preparation?: boolean;
    submission_enabled?: boolean;
  };
  answers: ApplicationAnswer[];
  supporting_evidence: EvidenceItem[];
  match_summary: ResumeOpportunityMatch | null;
  events: ApplicationEvent[];
  created_at: string;
  last_updated_at: string;
}

export type EmailClassification =
  | "APPLICATION_CONFIRMATION"
  | "INTERVIEW_INVITATION"
  | "ASSESSMENT_INVITE"
  | "OFFER_SELECTION"
  | "REJECTION"
  | "RECRUITER_FOLLOWUP"
  | "INTERNSHIP_ALERT"
  | "UNRELATED";

export type RecruiterResponseStatus =
  | "UNREAD"
  | "REVIEWED"
  | "DRAFT_READY"
  | "COPIED_FOR_MANUAL_SEND"
  | "ARCHIVED";

export interface GmailConnectionStatus {
  provider: "gmail";
  oauth_configured: boolean;
  connection_status: "NOT_CONNECTED" | "PENDING_OAUTH" | "CONNECTED" | "TOKEN_EXPIRED" | "REVOKED";
  account_email: string | null;
  granted_scopes: string[];
  read_only_enforced: true;
  outbound_sending_enabled: false;
  last_synced_at: string | null;
  expires_at: string | null;
  last_error: string | null;
}

export interface GmailOAuthStartResponse {
  authorization_url: string;
  state_issued: boolean;
  scope: string;
  read_only_enforced: true;
}

export interface RecruiterMessage {
  id: string;
  application_id: string | null;
  provider_message_id: string;
  sender: string;
  subject: string;
  message_summary: string;
  classification: EmailClassification;
  classification_confidence: string;
  matched_employer: string | null;
  confirmation_reference_extracted: string | null;
  requires_user_action: boolean;
  prompt_injection_flags: string[];
  suggested_draft: string | null;
  draft_approved_for_copy: boolean;
  is_sample: boolean;
  received_at: string;
  response_status: RecruiterResponseStatus;
  outbound_sending_enabled: false;
  updated_at: string;
}

export interface InboxSyncResponse {
  synced_count: number;
  linked_applications_count: number;
  prompt_injection_warnings: number;
  messages: RecruiterMessage[];
  note: string;
}

export type NotificationEventType =
  | "NEW_OPPORTUNITY"
  | "APPLICATION_SUBMITTED"
  | "ACTION_REQUIRED"
  | "APPROVAL_REQUIRED"
  | "RECRUITER_REPLY"
  | "INTERVIEW_INVITATION"
  | "ASSESSMENT_INVITE"
  | "OFFER_SELECTION"
  | "DEADLINE_REMINDER"
  | "AUTOMATION_ERROR";

export interface NotificationPreferences {
  new_opportunity: boolean;
  application_submitted: boolean;
  action_required: boolean;
  approval_required: boolean;
  recruiter_reply: boolean;
  interview_invitation: boolean;
  assessment_invite: boolean;
  offer_selection: boolean;
  deadline_reminder: boolean;
  automation_error: boolean;
  lock_screen_redact_employer: boolean;
}

export interface DeviceTokenItem {
  id: string;
  platform: "android_pwa" | "web_pwa" | "android";
  token_fingerprint: string;
  device_label: string | null;
  active: boolean;
  preferences: NotificationPreferences;
  last_used_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface NotificationItem {
  id: string;
  notification_type: NotificationEventType;
  title: string;
  message: string;
  push_title: string | null;
  push_body: string | null;
  deep_link: string | null;
  resource_type: string | null;
  resource_id: string | null;
  delivery_status: string;
  delivery_attempts: number;
  last_delivery_error: string | null;
  provider_message_id: string | null;
  is_sample: boolean;
  sent_at: string | null;
  read_at: string | null;
  created_at: string;
}

export interface NotificationSystemStatus {
  fcm_configured: boolean;
  vapid_public_key_configured: boolean;
  fcm_project_id_configured: boolean;
  active_devices_count: number;
  unread_count: number;
  failed_count: number;
  pwa_only_channel: true;
  lock_screen_privacy_enforced: true;
  authorization_mutation_allowed: false;
  outbound_email_enabled: false;
  real_portal_submission_enabled: false;
  setup_guide_path: string;
}

export interface ProactiveScanResponse {
  deadlines_emitted: number;
  opportunities_emitted: number;
  notifications: NotificationItem[];
  note: string;
}

export type ReadinessStatus =
  | "PASS"
  | "FAIL"
  | "WARNING"
  | "NOT_CONFIGURED"
  | "NOT_TESTED"
  | "BLOCKED";

export interface ReadinessCheckItem {
  key: string;
  label: string;
  status: ReadinessStatus;
  detail: string;
}

export interface ProductionReadinessAudit {
  overall_status: ReadinessStatus;
  deployment_environment: string;
  alembic_revision: string | null;
  expected_alembic_head: string;
  last_successful_backup_at: string | null;
  last_successful_restore_test_at: string | null;
  real_portal_submission_enabled: false;
  outbound_email_enabled: false;
  checks: ReadinessCheckItem[];
  evaluated_at: string;
}




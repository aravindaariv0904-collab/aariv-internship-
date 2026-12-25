# AARIV Career OS — Product Requirements Document (PRD)

**Version:** 1.0  
**Product Type:** Personal Autonomous Career & Internship Management Platform  
**Primary User:** Single individual (owner-controlled)  
**Hosting & Budget:** Cloud-first, strict free-tier infrastructure only  
**Application Authorization:** Automatic within explicitly approved deterministic rules

---

## 1. Objective

AARIV Career OS continuously discovers legitimate internship opportunities, verifies employer authenticity, evaluates eligibility deterministically against an editable career profile, assesses compensation and expenses, prepares truthful evidence-backed applications, submits qualifying applications under strict policy gates, tracks recruiter communication via Gmail OAuth, and notifies the user via Android push notifications (FCM).

## 2. Initial Career Profile (Editable & Versioned)

- **Degree:** B.Tech, Computer Science and Engineering (AI & ML)
- **Institution:** Kalasalingam Academy of Research and Education (India)
- **Graduation Year:** 2029
- **Latest Recorded CGPA:** 8.73 (requires periodic reconfirmation)
- **Career Direction:** Software Development Engineering, AI/ML Engineering, Generative AI Engineering
- **Primary Languages:** Python (primary), C++ (DSA)
- **Interests:** AI, ML, Generative AI, LLMs, AI Agents, Prompt Engineering, Software Engineering, Full Stack Development
- **Portfolio:** https://aravind-aariv.netlify.app/
- **GitHub:** https://github.com/aravindaariv0904-collab

All profile facts are editable, versioned in PostgreSQL, and never silently assumed current.

## 3. Opportunity Priority & Funding Policy

| Priority | Category | Policy |
|---|---|---|
| 1 | Paid remote internships (India or international) | Auto-submit if all policy gates pass |
| 2 | Fully funded international internships | Auto-submit if all policy gates pass |
| 3 | Paid government & public-sector internships (incl. AICTE) | Auto-submit if all policy gates pass |
| 4 | Paid India hybrid/on-site internships | Auto-submit only if location & logistics match preferences |
| 5 | Partially funded international internships | Calculate net expenses and request explicit approval |
| 6 | Unfunded international internships requiring travel | Calculate expenses; never auto-submit without explicit approval |
| Excluded | Unpaid government or AICTE internships | Reject |

## 4. Non-Negotiable Integrity & Safety Rules

1. **Three-State Eligibility:** Every requirement evaluates to `PASS`, `FAIL`, or `UNKNOWN`. `UNKNOWN` is never silently treated as `PASS`.
2. **Deterministic Policy Gate:** LLMs cannot override eligibility, funding classification, duplicate prevention, or auto-submission authorization.
3. **Human Handoff:** CAPTCHA, MFA, legal declarations, e-signatures, unverified personal questions, or automation-restricted portals always halt and notify the user.
4. **Submission Verification:** A click on Submit is never proof of submission; confirmation evidence (page/reference/email) is required before marking Submitted or sending a success notification.
5. **Truthfulness:** No fabricated skills, experience, academic achievements, or project results.
6. **Free-Tier Transparency:** Free cloud providers may sleep or throttle workers; the system displays last successful execution, failed jobs, retry state, and safely recovers.

## 5. Phased Delivery Plan

- **Phase 0:** Workspace isolation, structure, PRD, architecture, security & DB docs, status tracker.
- **Phase 1:** Next.js + FastAPI + PostgreSQL (`pgvector`) + Alembic migrations + Auth + Versioned Career Profile + Dashboard + Health checks.
- **Phase 2:** Opportunity model, source registry, CRUD/search/filtering, authenticity fields, duplicate detection.
- **Phase 3:** Deterministic eligibility engine, funding calculator, priority classification, rule unit tests.
- **Phase 4:** LangGraph multi-agent orchestration (Discovery, Authenticity, Eligibility, Funding) with retry/failure handling.
- **Phase 5:** Resume uploads (private storage), PyMuPDF extraction, evidence-based Q&A preparation, preview & approval.
- **Phase 6:** Playwright browser automation, mock employer portal, form detection, verification, CAPTCHA/MFA handoff, authorization gate.
- **Phase 7:** Gmail OAuth (read-only initially), email classification, recruiter tracking, draft responses.
- **Phase 8:** Firebase Cloud Messaging (FCM) Android push notifications, device tokens, deep links.
- **Phase 9:** Security test suite, backups, monitoring, free-tier cloud deployment documentation, acceptance suite.

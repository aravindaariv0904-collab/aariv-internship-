# Phase 8 — Free-Tier Firebase Cloud Messaging (FCM) Setup for Android PWA

AARIV Career OS delivers Android push notifications through the **existing Next.js Progressive Web App (PWA)** and **Firebase Cloud Messaging (FCM HTTP v1)** on Firebase's **free Spark Plan** (no credit card required, no separate native Android app required).

---

## Security & Privacy Guarantees

1. **Lock-Screen Privacy Enforced:** Push payloads sent through FCM NEVER contain raw recruiter email bodies, sender email addresses, private notes, phone numbers, OTPs, or OAuth tokens. Lock screens only show concise status alerts (e.g., *"Interview Alert — Open AARIV Career OS to review details"*).
2. **Verified Submission Gate:** `APPLICATION_SUBMITTED` notifications are only emitted after verified submission proof (`verified_submission=True` and a confirmed reference code).
3. **Read-Only Authorization Boundary:** The Notification Agent and FCM endpoints cannot modify `AuthorizationPolicy`, enable auto-submission, or enable outbound Gmail sending.
4. **Safe Internal Deep Links:** Clicking a notification only opens allowlisted relative dashboard paths (e.g. `/inbox?message=...`, `/opportunities?highlight=...`, `/applications`).

---

## Step 1 — Create a Free Firebase Project (Spark Plan)

1. Go to the Firebase Console and create a project (e.g. `aariv-career-os`).
2. Keep the project on the **Spark (Free)** plan — FCM is completely free with no billing upgrade required.
3. Add a **Web App** inside Project Settings → General → Your apps.

## Step 2 — Generate a Web Push VAPID Key Pair

1. In Firebase Console, open **Project Settings → Cloud Messaging → Web configuration → Web Push certificates**.
2. Click **Generate key pair** and copy the public VAPID key.
3. Add it to your local (gitignored) `.env`:

```env
FCM_VAPID_PUBLIC_KEY=your_public_vapid_key_here
```

## Step 3 — Generate a Service Account Key for Backend FCM HTTP v1 Delivery

1. Open **Project Settings → Service accounts → Generate new private key**.
2. Save the downloaded JSON file **outside Git** (for example, `aariv-career-os/storage/fcm-service-account.json` with `chmod 600` permissions — `storage/` is gitignored).
3. Add to `.env`:

```env
FCM_PROJECT_ID=your-firebase-project-id
FCM_SERVICE_ACCOUNT_PATH=./storage/fcm-service-account.json
```

> **Never commit** `fcm-service-account.json` or `.env` to GitHub.

## Step 4 — Install AARIV Career OS on Android Chrome (PWA)

1. Open your deployed HTTPS AARIV Career OS URL (or `localhost` during local testing) in **Android Chrome**.
2. Tap the browser menu (**⋮**) → **Add to Home screen / Install app** (served via `/manifest.webmanifest`).
3. Open the installed **AARIV Career OS** icon, navigate to **Notifications**, grant Notification permission, and register your Android PWA device token.
4. Use **Send Test Alert** in the Notifications page to confirm delivery, lock-screen redaction, and dashboard deep linking.

## Graceful Degradation (When FCM Is Unconfigured)

If `FCM_PROJECT_ID` or `FCM_SERVICE_ACCOUNT_PATH` is not configured yet:
- All notifications are still durably recorded in PostgreSQL with `delivery_status = "LOGGED_LOCAL_ONLY"`.
- Failures (e.g., expired/unregistered tokens or network errors) are recorded transparently (`FAILED` / `PARTIAL_FAILURE`) with a **Retry Push** control in the Notifications dashboard.

# Gmail Read-Only OAuth Setup Guide (Free Tier)

AARIV Career OS enforces strict **read-only Gmail access** (`https://www.googleapis.com/auth/gmail.readonly`) in Phase 7. Outbound email sending, auto-replies, and write scopes (`gmail.send`, `gmail.compose`, `gmail.modify`) are explicitly rejected by the backend.

## 1. Create Free Google Cloud OAuth Credentials
1. Open Google Cloud Console and select (or create) a free project.
2. Navigate to **APIs & Services → Library**, search for **Gmail API**, and enable it (free personal usage quota).
3. Navigate to **APIs & Services → OAuth consent screen**:
   - Choose **External** (Testing mode — no verification fee required for personal single-user use).
   - Add your own Gmail address under **Test users**.
   - Add ONLY the scope `https://www.googleapis.com/auth/gmail.readonly`.
4. Navigate to **APIs & Services → Credentials → Create Credentials → OAuth client ID** (Web application):
   - Authorized redirect URI: `http://localhost:8000/api/v1/integrations/gmail/callback` (or your production HTTPS callback URL).

## 2. Configure Local `.env` (Never Commit Secrets)
Add these keys to your gitignored `.env` file:
```env
GMAIL_OAUTH_CLIENT_ID=your-client-id.apps.googleusercontent.com
GMAIL_OAUTH_CLIENT_SECRET=your-client-secret
GMAIL_OAUTH_REDIRECT_URI=http://localhost:8000/api/v1/integrations/gmail/callback
```

## 3. Security Guarantees
- OAuth `state` parameter is HMAC-SHA256 hashed and verified against CSRF.
- Access & refresh tokens are encrypted at rest with Fernet (`ENCRYPTION_MASTER_KEY`) and never exposed to frontend JS or logs.
- All incoming emails are sanitized as untrusted input with prompt-injection quarantine.
- Disconnecting Gmail via **Recruiter Inbox → Disconnect Gmail** revokes the token and wipes encrypted credentials immediately.

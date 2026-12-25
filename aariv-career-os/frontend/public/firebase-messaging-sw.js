/* AARIV Career OS — Phase 8 Android PWA & FCM Web Push Service Worker
 *
 * Security invariants:
 * - Renders ONLY lock-screen-safe titles and generic bodies (no raw recruiter email content).
 * - Deep links are strictly validated to be internal relative dashboard routes starting with `/`.
 * - Cannot modify application authorization or trigger submissions.
 */

const ALLOWED_PREFIXES = [
  "/",
  "/opportunities",
  "/applications",
  "/inbox",
  "/resumes",
  "/funding",
  "/profile",
  "/automation",
  "/notifications",
  "/settings",
];

function sanitizeDeepLink(candidate) {
  if (typeof candidate !== "string") return "/notifications";
  const trimmed = candidate.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.includes("\\")) {
    return "/notifications";
  }
  const pathOnly = trimmed.split("?")[0].split("#")[0];
  const allowed =
    pathOnly === "/" ||
    ALLOWED_PREFIXES.some(
      (prefix) => prefix !== "/" && (pathOnly === prefix || pathOnly.startsWith(`${prefix}/`))
    );
  return allowed ? trimmed : "/notifications";
}

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch {
    payload = {};
  }

  const notif = payload.notification || {};
  const data = payload.data || {};
  const title =
    typeof notif.title === "string" && notif.title.trim()
      ? notif.title.trim().slice(0, 140)
      : "AARIV Career OS Update";
  const body =
    typeof notif.body === "string" && notif.body.trim()
      ? notif.body.trim().slice(0, 220)
      : "Open AARIV Career OS to review your latest career update.";
  const deepLink = sanitizeDeepLink(data.deep_link || (payload.fcmOptions && payload.fcmOptions.link));

  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      icon: "/icon-192.svg",
      badge: "/icon-192.svg",
      tag: data.notification_type ? `aariv-${String(data.notification_type).toLowerCase()}` : "aariv-update",
      data: {
        deep_link: deepLink,
        notification_id: data.notification_id || null,
      },
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const deepLink = sanitizeDeepLink(event.notification?.data?.deep_link);
  const targetUrl = new URL(deepLink, self.location.origin).href;

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windowClients) => {
      for (const client of windowClients) {
        if (client.url.startsWith(self.location.origin) && "focus" in client) {
          client.navigate(targetUrl);
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(targetUrl);
      }
      return undefined;
    })
  );
});

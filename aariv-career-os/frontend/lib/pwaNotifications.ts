"use client";

export interface PwaCapabilities {
  serviceWorkerSupported: boolean;
  notificationsSupported: boolean;
  pushSupported: boolean;
  permission: NotificationPermission | "unsupported";
  isStandalonePwa: boolean;
}

export function getPwaCapabilities(): PwaCapabilities {
  if (typeof window === "undefined") {
    return {
      serviceWorkerSupported: false,
      notificationsSupported: false,
      pushSupported: false,
      permission: "unsupported",
      isStandalonePwa: false,
    };
  }

  const serviceWorkerSupported = "serviceWorker" in navigator;
  const notificationsSupported = "Notification" in window;
  const pushSupported = "PushManager" in window;
  const permission: NotificationPermission | "unsupported" = notificationsSupported
    ? Notification.permission
    : "unsupported";
  const isStandalonePwa =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(display-mode: standalone)").matches;

  return {
    serviceWorkerSupported,
    notificationsSupported,
    pushSupported,
    permission,
    isStandalonePwa,
  };
}

export async function registerPwaServiceWorker(): Promise<{
  ok: boolean;
  scope?: string;
  error?: string;
}> {
  if (typeof window === "undefined" || !("serviceWorker" in navigator)) {
    return { ok: false, error: "Service Workers are not supported in this browser." };
  }
  try {
    const reg = await navigator.serviceWorker.register("/firebase-messaging-sw.js", {
      scope: "/",
    });
    return { ok: true, scope: reg.scope };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : "Failed to register PWA service worker.",
    };
  }
}

export async function requestBrowserNotificationPermission(): Promise<
  NotificationPermission | "unsupported"
> {
  if (typeof window === "undefined" || !("Notification" in window)) {
    return "unsupported";
  }
  return Notification.requestPermission();
}

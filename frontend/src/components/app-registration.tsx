"use client";

import { useEffect, useSyncExternalStore } from "react";

type InstallPrompt = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};
type InstallState = { installed: boolean; ios: boolean; prompt: InstallPrompt | null };
let state: InstallState | null = null;
const listeners = new Set<() => void>();
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
function update(next: InstallState) {
  state = next;
  listeners.forEach(fn => fn());
}
export function useInstallState() {
  return useSyncExternalStore(subscribe, () => state, () => null);
}

export async function installApp() {
  const event = state?.prompt;
  if (!event || !state) return;
  update({ ...state, prompt: null });
  await event.prompt();
  return (await event.userChoice).outcome;
}

export function AppRegistration() {
  useEffect(() => {
    const display = window.matchMedia("(display-mode: standalone)");
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
      (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const refresh = () => update({
      installed: display.matches || Boolean((navigator as Navigator & { standalone?: boolean }).standalone),
      ios, prompt: state?.prompt ?? null,
    });
    function available(event: Event) {
      event.preventDefault();
      update({ installed: false, ios, prompt: event as InstallPrompt });
    }
    const installed = () => update({ installed: true, ios, prompt: null });
    refresh();
    display.addEventListener("change", refresh);
    window.addEventListener("beforeinstallprompt", available);
    window.addEventListener("appinstalled", installed);
    if ("serviceWorker" in navigator && window.isSecureContext) {
      void navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {
        // Settings show registration failures and offer a retry.
      });
    }
    return () => {
      display.removeEventListener("change", refresh);
      window.removeEventListener("beforeinstallprompt", available);
      window.removeEventListener("appinstalled", installed);
    };
  }, []);
  return null;
}

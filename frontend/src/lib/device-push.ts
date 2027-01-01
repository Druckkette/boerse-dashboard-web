export function supportsPush() {
  return window.isSecureContext && "serviceWorker" in navigator &&
    "PushManager" in window && "Notification" in window;
}

export async function deviceId(subscription: PushSubscription) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(subscription.endpoint));
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
}

export async function browserSubscription() {
  if (!supportsPush()) return null;
  const worker = await navigator.serviceWorker.getRegistration("/");
  return await worker?.pushManager?.getSubscription() ?? null;
}

export function deviceLabel() {
  const agent = navigator.userAgent;
  if (agent.includes("iPhone")) return "iPhone";
  if (agent.includes("iPad") || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)) return "iPad";
  return ["Android", "Mac", "Windows", "Linux"].find(label => agent.includes(label)) ?? "Browser";
}

export function decodeKey(value: string) {
  const data = atob(value.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(value.length / 4) * 4, "="));
  return Uint8Array.from(data, c => c.charCodeAt(0));
}

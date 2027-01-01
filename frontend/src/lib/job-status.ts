import type { Job } from "./types/api";

export function jobOutcome(job: Pick<Job, "status" | "result">) {
  const { status, result } = job;
  const labels = {
    queued: "Wartet", running: "Läuft", done: "Abgeschlossen",
    failed: "Fehlgeschlagen", skipped: "Übersprungen", cancelled: "Abgebrochen",
  };
  if (status === "done") {
    const failed = Number(result.failed ?? 0);
    if ((failed > 0 && !result.completed) || (result.ok === false && !result.partial)) {
      return { label: labels.failed, tone: "bad" } as const;
    }
    if (result.partial || failed > 0) return { label: "Teilweise abgeschlossen", tone: "warning" } as const;
    if (result.waiting_source) return { label: "Wartet auf Quelle", tone: "warning" } as const;
  }
  const tone = { queued: "neutral", running: "warning", done: "good", failed: "bad",
    skipped: "neutral", cancelled: "neutral" } as const;
  return { label: labels[status], tone: tone[status] };
}

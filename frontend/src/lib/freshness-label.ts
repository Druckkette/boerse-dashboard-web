import type { ServiceFreshness } from "@/lib/types/api";

export function freshnessStatusLabel(item: ServiceFreshness) {
  if (item.metadata?.not_applicable) return "Nicht erforderlich";
  if (item.status === "fresh") return "Aktuell";
  if (item.status === "missing") return "Fehlt";
  if (item.name === "institutional_13f" && item.metadata?.report_period_current) return "Teilabdeckung";
  if (item.name === "fundamentals_tracked" && Number(item.metadata?.current_count) > 0) return "Teilweise aktuell";
  return "Veraltet";
}

import type { ReactNode } from "react";
import { SettingsFrame } from "@/features/settings/settings-frame";

export function AdminNavigation({ children }: { children: ReactNode }) {
  return <>
    <h1 className="mb-5 text-2xl font-semibold">Einstellungen</h1>
    <SettingsFrame>{children}</SettingsFrame>
  </>;
}

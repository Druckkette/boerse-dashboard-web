import type { Metadata, Viewport } from "next";
import { AppRegistration } from "@/components/app-registration";
import { cookies } from "next/headers";
import { UiModeProvider } from "@/components/ui/ui-mode-provider";
import { connection } from "next/server";
import { isBetaMode } from "@/lib/beta/policy";
import { BetaModeProvider } from "@/components/beta-mode-provider";
import "./globals.css";
import "@/components/studio/studio.css";
import { QueryProvider } from "@/components/query-provider";
import { AppShell } from "@/components/ui/app-shell";
import { MemberAccess, MemberScope, type Member } from "@/components/member";

export const viewport: Viewport = { themeColor: "#103d36" };

export const metadata: Metadata = {
  manifest: "/manifest.webmanifest",
  applicationName: "Börse ohne Bauchgefühl",
  appleWebApp: { capable: true, title: "Börse", statusBarStyle: "default" },
  icons: { icon: "/app-192.png", apple: "/app-180.png" },
  title: "Börse ohne Bauchgefühl",
  description: "Regelbasierte Trading- und Portfolio-Web-App"
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  await connection();
  const beta = isBetaMode();
  const jar = await cookies();
  let member: Member | null = null;
  if (process.env.APP_MEMBERS === "1") {
    const session = jar.get("__Host-bob-session")?.value;
    let offline = false;
    if (session && /^[a-zA-Z0-9_-]{43}$/.test(session)) {
      try {
        const response = await fetch("http://member-api:8000/api/v1/account/me", {
          cache:"no-store", headers:{cookie:"__Host-bob-session="+session}, redirect:"error", signal:AbortSignal.timeout(6000)
        });
        if (response.ok) member = await response.json();
        else offline = response.status !== 401;
      } catch { offline = true; }
    }
    if (!member) return <html lang="de"><body><AppRegistration/><MemberAccess offline={offline}/></body></html>;
  }
  const value = member?.design ?? jar.get("dashboard-ui")?.value;
  const mode = value==="studio" || value==="classic" || value==="journal" ? value : "product";
  return (
    <html lang="de" data-ui={mode==="journal"?"product":mode} data-design={mode} data-member={member?.id}>
      <body>
        {member && <AppRegistration/>}
        <MemberScope member={member}>
        <BetaModeProvider beta={beta}>
          <UiModeProvider initialMode={mode}>
            <QueryProvider beta={beta}><AppShell>{children}</AppShell></QueryProvider>
          </UiModeProvider>
        </BetaModeProvider>
        </MemberScope>
      </body>
    </html>
  );
}

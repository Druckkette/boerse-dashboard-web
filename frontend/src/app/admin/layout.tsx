import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { AdminNavigation } from "./navigation";

export default async function AdminLayout({children}: {children: ReactNode}) {
  const token = (await cookies()).get("__Host-bob-session")?.value;
  if (process.env.APP_MEMBERS !== "1" || !token || !/^[\w-]{43}$/.test(token)) notFound();
  const response = await fetch("http://member-api:8000/api/v1/account/me", {
    headers: {cookie: "__Host-bob-session=" + token},
    cache: "no-store", redirect: "error", signal: AbortSignal.timeout(6000),
  });
  if (!response.ok || !(await response.json()).is_admin) notFound();
  return <main className="mx-auto w-full max-w-[1440px] px-3 py-5 sm:px-7">
    <AdminNavigation>{children}</AdminNavigation>
  </main>;
}

import { MemberAccess } from "@/components/member";
import { notFound } from "next/navigation";
import { connection } from "next/server";

export default async function Access() {
  await connection();
  if (process.env.APP_MEMBERS !== "1") notFound();
  return <MemberAccess />;
}

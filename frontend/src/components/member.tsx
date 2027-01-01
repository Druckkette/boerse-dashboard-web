"use client";
import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { browserSubscription, deviceId } from "@/lib/device-push";
import {Mark} from "./studio/brand";
import { LogOut, ShieldCheck, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { jobOutcome } from "@/lib/job-status";
import { api } from "@/lib/api/client";
import styles from "./member.module.css";

export type Member = { is_admin?: boolean; id: string; name: string; email: string; design: "studio" | "journal" | "classic" | "product" };
const Identity = createContext<Member | null>(null);
export const useMember = () => useContext(Identity);

export async function accountCall(path: string, data?: object, method="POST") {
  const id = document.documentElement.dataset.member;
  const response = await fetch("/api/v1/account/" + path, {
    method, cache: "no-store",
    headers: { "Content-Type":"application/json", ...(id ? {"x-member-context":id} : {}) },
    body: data ? JSON.stringify(data) : undefined
  });
  if (response.status === 401 && path !== "login") {
    location.replace("/");
    throw Error("Sitzung beendet.");
  }
  const value = await response.json().catch(() => null);
  if (!response.ok || !value) throw Error(value?.detail || "Der Dienst ist gerade nicht erreichbar.");
  return value;
}

function leave(next = "/") {
  try { localStorage.setItem("bob-session-change", Date.now().toString()); } catch {}
  window.location.replace(next);
}

export function MemberScope({member,children}:{member:Member|null; children:ReactNode}) {
  const path = usePathname();
  useEffect(() => {
    if (!member) return;
    const update = (e:StorageEvent) => { if (e.key==="bob-session-change") location.replace("/"); };
    const check = () => { if (!document.hidden) void accountCall("me",undefined,"GET").catch(()=>{}); };
    const restore = (e:PageTransitionEvent) => { if(e.persisted) location.reload(); };
    const expiry = setInterval(check,60000);
    window.addEventListener("storage",update);
    window.addEventListener("pageshow",restore);
    document.addEventListener("visibilitychange",check);
    return () => {
      clearInterval(expiry);
      window.removeEventListener("storage",update);
      window.removeEventListener("pageshow",restore);
      document.removeEventListener("visibilitychange",check);
    };
  },[member]);
  if (member && path === "/zugang") return <MemberAccess/>;
  return <Identity.Provider value={member}>{children}</Identity.Provider>;
}

export async function logout(all=false) {
  try {
    const current = await browserSubscription().catch(() => null);
    const device = current ? await deviceId(current).catch(() => undefined) : undefined;
    await accountCall(all?"logout?everywhere=true":"logout", { device });
    if (current) await current.unsubscribe().catch(() => false);
    leave();
  }
  catch { window.alert("Abmelden fehlgeschlagen. Bitte erneut versuchen."); }
}

export function MemberMenu(){
  const member = useMember();
  if(!member) return null;
  return <div className={styles.menu+" account-menu"}>
    {member.is_admin&&<Link href="/admin" title="Zentrale Verwaltung" aria-label="Verwaltung"><ShieldCheck size={18}/><span className="hidden xl:inline">Verwaltung</span></Link>}
    <a href="/settings#konto" aria-label="Mein Konto" title={member.name}><UserRound size={17}/><span className="hidden max-w-24 truncate pl-2 2xl:block">{member.name}</span></a>
    <button type="button" onClick={()=>void logout()} aria-label="Abmelden" title="Abmelden"><LogOut size={17}/></button>
  </div>;
}

export function MemberAccess({offline=false}:{offline?:boolean}) {
  const [link,setLink] = useState<{kind:string;token:string}|null>(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  useEffect(()=>{
    const timer = window.setTimeout(()=>{
    const result = location.hash.match(/^#(invite|reset)=([a-zA-Z0-9_-]{43})$/);
    if (result) {
      setLink({kind:result[1],token:result[2]});
      history.replaceState(null,"",location.pathname);
    } else if (location.pathname==="/zugang") setError("Bitte öffne deinen persönlichen Link erneut oder melde dich mit deinem Passwort an.");
    },0);
    return ()=>window.clearTimeout(timer);
  },[]);
  const title = link ? link.kind === "invite" ? "Konto aktivieren" : "Neues Passwort festlegen" : "Anmelden";
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const values=new FormData(event.currentTarget);
    const password=values.get("password");
    if (link && password!==values.get("confirm")) return setError("Die Passwörter stimmen nicht überein.");
    setBusy(true);setError("");
    try {
      const current = await browserSubscription().catch(() => null);
      const device = current ? await deviceId(current).catch(() => undefined) : undefined;
      await accountCall("login", {email:values.get("email"),password,token:link?.token || "",
        device, device_auth: current?.toJSON().keys?.auth});
      const section = location.pathname === "/settings" && ["#app", "#notifications", "#meldungen"].includes(location.hash)
        ? location.hash : "";
      leave(link || location.pathname==="/zugang" ? "/" : location.pathname + location.search + section);
    } catch (e) {setError((e as Error).message);setBusy(false);}
  }
  return <main className={styles.access}>
    <section className={styles.panel}>
      <div className={styles.brand}><Mark/>Börse ohne Bauchgefühl</div>
      <h1>{offline?"Anmeldung nicht erreichbar":title}</h1>
      {offline ? <button className={styles.primary} onClick={()=>location.reload()}>Erneut versuchen</button> : <>
      <p>{link?"Gib die E-Mail-Adresse ein, für die du den Link erhalten hast. Wähle ein Passwort mit mindestens 12 Zeichen.":"Öffne dein persönliches Dashboard mit Depot, Watchlists und Handelstagebuch."}</p>
      <form className={styles.fields} onSubmit={submit} key={link?.kind}>
        <label>E-Mail-Adresse<input type="email" name="email" autoComplete="username" required maxLength={254}/></label>
        <label>{link?"Neues Passwort":"Passwort"}<input name="password" type="password" minLength={link?12:1} maxLength={128} required autoComplete={link?"new-password":"current-password"}/></label>
        {link && <label>Passwort wiederholen<input name="confirm" type="password" autoComplete="new-password" required/></label>}
        {error && <span role="alert">{error}</span>}
        <button className={styles.primary} disabled={busy}>{busy?"Bitte warten …":title}</button>
      </form>
      {link?<Link href="/">Zur Anmeldung</Link>:<details><summary>Erster Zugang oder Passwort vergessen?</summary><p>Das Dashboard ist nur mit persönlicher Einladung zugänglich. Bitte den Betreiber um einen Einladungslink oder einen Link zum Zurücksetzen deines Passworts.</p></details>}
      </>}
    </section>
  </main>;
}

export function MemberJobs(){
 const query=useQuery({queryKey:["jobs"],queryFn:api.jobs,refetchInterval:10000});
 const [busy,setBusy]=useState(false);
 const [message,setMessage]=useState("");

 async function cancel(id:string){
   if(!confirm("Diesen Auftrag abbrechen? Bereits bearbeitete Schritte bleiben erhalten."))return;
   setBusy(true);
   try {
     const result=await api.cancelJob(id);
     setMessage(result.job.message||"Status aktualisiert.");
     await query.refetch();
   } catch(e){setMessage((e as Error).message);}
   finally{setBusy(false);}
 }
 const actions = [
   ["archive_portfolio_prices","Depotkurse sichern"],
   ["position_atr_monitor","Positionen prüfen"],
   ["backfill_trade_journal_contexts","Journal ergänzen"],
   ["refresh_stock_assessments","Aktien neu bewerten"],
 ] as const;
 async function run(type:typeof actions[number][0]){
   setBusy(true);setMessage("");
   try {
     const job=await api.startJob({type,payload:{source:"dashboard"}});
     setMessage(job.message||"Auftrag angenommen.");
     await query.refetch();
   } catch(e){setMessage((e as Error).message);}
   finally{setBusy(false);}
 }
 return <section className="dashboard-section space-y-3"><h2 className="font-semibold">Aktionen und Verlauf</h2><p>Marktdaten werden zentral aktualisiert. Hier siehst du die Aufträge für dein Konto.</p>
 <div className="flex flex-wrap gap-2">{actions.map(([key,label])=><button type="button" className="rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:opacity-50" disabled={busy||query.data?.some(j=>j.job_type===key&&["queued","running"].includes(j.status))} key={key} onClick={()=>void run(key)}>{label}</button>)}</div>
 <p role="status">{message}</p>
 {query.isLoading?"Wird geladen …":query.isError?"Aufträge nicht verfügbar.":!query.data?.length?"Noch keine Aufträge.":query.data.map(job=><article key={job.job_id} className="space-y-1 border-t border-slate-200 py-3 text-sm [overflow-wrap:anywhere]">
   <div className="flex flex-wrap justify-between gap-2"><strong>{job.current_step || actions.find(([type])=>type===job.job_type)?.[1] || job.job_type}</strong>
     <span className={jobOutcome(job).tone === "warning" ? "text-amber-800" : jobOutcome(job).tone === "bad" ? "text-red-700" : ""}>
       {jobOutcome(job).label}{["running", "queued"].includes(job.status) ? ` · ${job.progress}%` : ""}
     </span></div>
   <div className="text-xs text-slate-500">{new Date(job.created_at).toLocaleString("de-DE")}</div>
   {job.message&&<p>{job.message}</p>}
   {job.status==="failed"&&job.error_message&&<p className="text-red-700">{job.error_message}</p>}
   {["queued","running"].includes(job.status)&&<>
     <progress className="w-full accent-teal-700" aria-label="Fortschritt" value={job.progress} max={100}/>
     <button className="text-teal-800 underline" disabled={busy} onClick={()=>void cancel(job.job_id)}>Abbrechen</button>
   </>}
 </article>)}
 <Link className="block font-semibold text-teal-800" href="/settings#konto">Zum Konto</Link></section>;
}

"use client";
import {useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {useMember} from "@/components/member";

type Account = {id:string; name:string; email:string; disabled:boolean; active:boolean;
  sessions:number; expires:string|null; token_kind:string|null};
async function accounts(body?:object) {
  const response=await fetch("/api/v1/admin/accounts",{
    method:body?"POST":"GET",cache:"no-store",
    headers:{"content-type":"application/json","x-member-context":document.documentElement.dataset.member||""},
    body:body?JSON.stringify(body):undefined,
  });
  const result=await response.json();
  if(!response.ok) throw Error(typeof result.detail==="string"?result.detail:"Die Änderung ist fehlgeschlagen.");
  return result;
}
const button="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold disabled:opacity-50";
export default function Accounts() {
  const me=useMember();
  const users=useQuery<Account[]>({queryKey:["admin-accounts"],queryFn:()=>accounts(),refetchInterval:60000});
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const [link,setLink]=useState("");
  async function send(action:string, data:Record<string,string>, form?:HTMLFormElement) {
    if(busy) return;
    setBusy(true);setLink("");setMessage("");
    try {
      const result=await accounts({action,...data});
      if(result.link){
        setLink(result.link);
        setMessage("Link erstellt. Kopiere ihn jetzt und gib ihn persönlich weiter. Es wurde keine E-Mail versendet.");
      } else setMessage("Änderung gespeichert.");
      form?.reset();
      await users.refetch();
    } catch(e) {setMessage((e as Error).message);}
    finally {setBusy(false);}
  }
  function editor(person?:Account) {
    return <form className="flex flex-wrap items-end gap-3" onSubmit={e=>{
      e.preventDefault();
      const f=e.currentTarget, values=new FormData(f);
      if(person && !confirm("Kontodaten ändern und aktive Sitzungen beenden?")) return;
      void send(person?"edit":"invite",{id:person?.id||"",name:String(values.get("name")),email:String(values.get("email"))},person?undefined:f);
    }}>
      <label className="min-w-0 flex-1 basis-52 text-sm">Name<input required className="input-dark mt-1 w-full" name="name" defaultValue={person?.name} maxLength={64}/></label>
      <label className="min-w-0 flex-1 basis-52 text-sm">E-Mail<input required type="email" name="email" defaultValue={person?.email} maxLength={254} className="input-dark mt-1 w-full"/></label>
      <button disabled={busy} className={button+" bg-teal-800 text-white!"}>{person?"Speichern":"Einladung erstellen"}</button>
    </form>;
  }
  return <div className="space-y-4">
    <section className="dashboard-section space-y-3">
      <h2 className="font-semibold">Nutzer einladen</h2>
      <p className="text-sm">Neue Konten erhalten einen eigenen Bereich ohne Verwaltungsrechte. Einladungen gelten 72 Stunden, Passwortlinks eine Stunde.</p>
      {editor()}
    </section>
    {message&&<section role="status" className="dashboard-section space-y-2 break-words"><p>{message}</p>
      {link&&<><input aria-label="Persönlicher Link" className="input-dark w-full" value={link} readOnly onFocus={e=>e.target.select()}/>
        <button className={button} onClick={()=>navigator.clipboard.writeText(link).then(()=>setMessage("Link kopiert."),()=>setMessage("Markiere den Link zum Kopieren."))}>Link kopieren</button>
        <button className={button} onClick={()=>{setLink("");setMessage("");}}>Ausblenden</button></>}
    </section>}
    {users.isLoading&&<p>Konten werden geladen …</p>}{users.isError&&<p role="alert">Konten konnten nicht geladen werden.</p>}
    {users.data?.map(user=><section className="dashboard-section space-y-3" key={user.id}>
      <h2 className="break-words font-semibold">{user.name} · {me?.id===user.id?"Administrator":user.disabled?"Gesperrt":user.active?"Aktiv":"Eingeladen"}</h2>
      <p className="break-all text-sm">{user.email} · {user.sessions} aktive Sitzungen</p>
      {user.token_kind&&user.expires&&<p className="text-sm">Link läuft ab am {new Date(user.expires).toLocaleString("de-DE")}</p>}
      {me?.id!==user.id&&<>
        <div className="flex flex-wrap gap-2">
          {!user.disabled&&<button disabled={busy} className={button} onClick={()=>void send("link",{id:user.id})}>{user.active?"Passwortlink erstellen":"Neue Einladung"}</button>}
          {user.token_kind&&<button disabled={busy} className={button} onClick={()=>void send("revoke",{id:user.id})}>Link widerrufen</button>}
          {user.sessions>0&&<button disabled={busy} className={button} onClick={()=>void send("logout",{id:user.id})}>Sitzungen beenden</button>}
          <button disabled={busy} className={button} onClick={()=>{if(user.disabled||confirm("Zugang für "+user.name+" sperren?"))void send(user.disabled?"enable":"disable",{id:user.id});}}>{user.disabled?"Freigeben":"Sperren"}</button>
          {user.disabled&&<button disabled={busy} className={button+" text-red-700"} onClick={()=>{
            const email=prompt("Alle persönlichen Daten dieses Kontos endgültig löschen? Zur Bestätigung E-Mail-Adresse eingeben.");
            if(email===user.email)void send("delete",{id:user.id,email});
          }}>Konto löschen</button>}
        </div>
        <details><summary className="mb-2 cursor-pointer text-sm">Kontodaten ändern</summary>{editor(user)}</details>
      </>}
    </section>)}
  </div>;
}

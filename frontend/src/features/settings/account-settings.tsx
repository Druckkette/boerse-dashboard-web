"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { accountCall, logout, useMember } from "@/components/member";
import { useUiDraft } from "@/components/ui/ui-mode-provider";
import styles from "@/components/member.module.css";

export function AccountSettings() {
  const member = useMember();
  const router = useRouter();
  const [name, setName] = useState(member?.name ?? "");
  const [savedName, setSavedName] = useState(name);
  const [passwordDirty, setPasswordDirty] = useState(false);
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const nameDirty = name !== savedName;
  useUiDraft(nameDirty || passwordDirty);
  if (!member) return null;

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    setNotice("");
    setSaving(true);
    try {
      if (values.has("name")) {
        const trimmed = name.trim();
        if (!trimmed) throw Error("Bitte einen Anzeigenamen eingeben.");
        await accountCall("me", {name: trimmed}, "PATCH");
        setSavedName(trimmed);
        setName(trimmed);
        setNotice("Anzeigename gespeichert.");
        router.refresh();
      } else {
        if (values.get("new_password") !== values.get("confirm")) throw Error("Passwörter stimmen nicht überein.");
        await accountCall("password", {password: values.get("password"), new_password: values.get("new_password")});
        form.reset();
        setNotice("Passwort geändert. Alle anderen Sitzungen wurden beendet.");
      }
    } catch (error) {
      setNotice((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return <section id="konto" className="dashboard-section scroll-mt-32 space-y-3">
    <h2 className="text-lg font-semibold">Mein Konto</h2>
    <p>{savedName} · {member.email}</p>
    <form className={styles.fields} onSubmit={save}>
      <label>Anzeigename<input name="name" disabled={saving} value={name} maxLength={64} required
        onChange={event => {setName(event.target.value); setNotice("");}}/></label>
      <button className={styles.primary} disabled={saving || !nameDirty}>Name speichern</button>
      {nameDirty && <button type="button" disabled={saving} onClick={() => setName(savedName)}>Namen verwerfen</button>}
    </form>
    <form className={styles.fields} onSubmit={save} onReset={() => setPasswordDirty(false)}
      onChange={event => {
        setPasswordDirty(Array.from(new FormData(event.currentTarget).values()).some(Boolean));
        setNotice("");
      }}>
      <label>Aktuelles Passwort<input type="password" name="password" disabled={saving} required autoComplete="current-password"/></label>
      <label>Neues Passwort · mindestens 12 Zeichen<input type="password" name="new_password" disabled={saving} required minLength={12} maxLength={128} autoComplete="new-password"/></label>
      <label>Passwort wiederholen<input type="password" name="confirm" disabled={saving} required autoComplete="new-password"/></label>
      <button className={styles.primary} disabled={saving}>Passwort ändern</button>
      {passwordDirty && <button type="reset" disabled={saving}>Passworteingabe verwerfen</button>}
    </form>
    <p role="status">{notice}</p>
    <div className="flex flex-wrap gap-4 text-sm font-semibold text-teal-800">
      <button type="button" onClick={() => void logout()}>Abmelden</button>
      <button type="button" onClick={() => void logout(true)}>Auf allen Geräten abmelden</button>
    </div>
  </section>;
}

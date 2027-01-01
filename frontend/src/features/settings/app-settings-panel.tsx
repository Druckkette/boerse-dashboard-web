"use client";

import { useCallback, useEffect, useState } from "react";
import { Bell, BellRing, Check, Download, Send, Smartphone } from "lucide-react";
import { accountCall } from "@/components/member";
import { installApp, useInstallState } from "@/components/app-registration";
import { browserSubscription, decodeKey, deviceId, deviceLabel, supportsPush } from "@/lib/device-push";
import styles from "./app-settings.module.css";

type Device = { id: string; label: string; created_at: string };
type Config = { publicKey: string | null; devices: Device[] };
type State = { config: Config; local: string | null; permission: NotificationPermission | "unsupported" };

async function readState(): Promise<State> {
  const config: Config = await accountCall("push", undefined, "GET");
  const subscription = await browserSubscription();
  return { config, local: subscription ? await deviceId(subscription) : null,
    permission: supportsPush() ? Notification.permission : "unsupported" };
}

export function AppSettingsPanel() {
  const install = useInstallState();
  const [state, setState] = useState<State | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      setState(await readState());
    } catch {
      setError("Gerätestatus konnte nicht geladen werden. Bitte erneut versuchen.");
    }
  }, []);
  useEffect(() => {
    if (busy) return;
    let active = true;
    void readState().then(value => { if (active) setState(value); }).catch(() => {
      if (active) setError("Gerätestatus konnte nicht geladen werden.");
    });
    function visible() { if (!document.hidden) void refresh(); }
    document.addEventListener("visibilitychange", visible);
    return () => { active = false; document.removeEventListener("visibilitychange", visible); };
  }, [busy, refresh]);

  const device = state?.config.devices.find(d => d.id === state.local);
  const active = Boolean(device && state?.permission === "granted");
  const iosInstall = install?.ios && !install.installed;
  const unavailable = !state ? "" : iosInstall ? "Öffne die installierte App auf dem Home-Bildschirm, um Push zu aktivieren."
    : state.permission === "unsupported" ? "Dieser Browser unterstützt hier kein Web-Push. Verwende einen aktuellen Browser über HTTPS."
    : !state.config.publicKey ? "Der Server ist noch nicht für Web-Push eingerichtet."
    : state.permission === "denied" ? "Benachrichtigungen sind gesperrt. Erlaube sie in den Website- oder Geräteeinstellungen und kehre hierher zurück."
    : "";

  async function run(action: () => Promise<string>) {
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      setMessage(await action());
    } catch (reason) {
      setError(reason instanceof DOMException ? "Der Browser konnte Push nicht einrichten. Prüfe die Berechtigungen und die Internetverbindung."
        : reason instanceof Error ? reason.message : "Bitte erneut versuchen.");
    } finally {
      setBusy(false);
    }
  }

  async function enable() {
    if (!state?.config.publicKey) throw Error("Web-Push ist nicht verfügbar.");
    if (await Notification.requestPermission() !== "granted")
      throw Error("Es wurde keine Berechtigung erteilt. Push bleibt ausgeschaltet.");
    await navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" });
    const registration = await Promise.race([
      navigator.serviceWorker.ready,
      new Promise<never>((_, reject) => setTimeout(() => reject(Error("App noch nicht bereit. Bitte erneut versuchen.")), 12000)),
    ]);
    const previous = await registration.pushManager.getSubscription();
    if (previous) {
      if (device) await accountCall("push/remove", { id: device.id });
      await previous.unsubscribe();
    }
    const subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true, applicationServerKey: decodeKey(state.config.publicKey),
    });
    try {
      await accountCall("push", { subscription: subscription.toJSON(), label: deviceLabel() });
    } catch (reason) {
      await subscription.unsubscribe().catch(() => false);
      throw reason;
    }
    return "Web-Push ist auf diesem Gerät aktiv. Du kannst jetzt eine Testnachricht senden.";
  }

  async function remove(target: Device) {
    await accountCall("push/remove", { id: target.id });
    if (state?.local === target.id) {
      const current = await browserSubscription();
      if (current && await deviceId(current) === target.id) await current.unsubscribe().catch(() => false);
    }
    return "Der Versand an dieses Gerät ist ausgeschaltet.";
  }

  return <div className={styles.stack}>
    <section className={styles.card}>
      <div className={styles.heading}>
        <span className={styles.tile}><Smartphone size={22}/></span>
        <div><h2>Dashboard als App</h2><p>Direkt vom Startbildschirm oder Dock öffnen.</p></div>
      </div>
      {install?.installed ? <strong className={styles.success}><Check size={17}/>Als App eingerichtet</strong>
        : install?.prompt ? <button className={styles.primary} type="button" disabled={busy} onClick={() => void run(async () =>
          (await installApp()) === "accepted" ? "Installation gestartet." : "Installation abgebrochen."
        )}><Download size={17}/>App installieren</button>
        : iosInstall ? <p>Öffne diese Seite in Safari. Tippe auf „Teilen“, dann auf „Zum Home-Bildschirm“ und „Hinzufügen“.</p>
        : <p>Wähle im Browsermenü „App installieren“ oder „Zum Startbildschirm hinzufügen“. Auf dem Mac findest du in Safari unter „Ablage“ die Option „Zum Dock hinzufügen“.</p>}
    </section>
    <section className={styles.card}>
      <div className={styles.heading}>
        <span className={styles.tile}>{active ? <BellRing size={22}/> : <Bell size={22}/>}</span>
        <div><h2>Web-Push auf diesem Gerät</h2><p>{!state ? (error ? "Status nicht verfügbar" : "Status wird geprüft…") : active ? "Aktiv für dieses Konto" : "Ausgeschaltet"}</p></div>
      </div>
      <p>Erhalte persönliche Alarme, Hinweise aus dem Positionsmonitor und die Tagesübersicht auch bei geschlossener App. Auf dem Sperrbildschirm bleiben Aktien und Beträge verborgen.</p>
      {unavailable && <p className={styles.note}>{unavailable}</p>}
      <div className={styles.actions}>
        {!active && !unavailable && state && <button className={styles.primary} type="button" disabled={busy}
          onClick={() => void run(enable)}><Bell size={16}/>Push aktivieren</button>}
        {active && device && <button className={styles.primary} type="button" disabled={busy} onClick={() => void run(async () => {
          await accountCall("push/test", { id: device.id });
          return "Der Push-Dienst hat die Testnachricht angenommen. Prüfe die Mitteilungen auf diesem Gerät.";
        })}><Send size={16}/>Testnachricht senden</button>}
        {device && <button type="button" disabled={busy} onClick={() => void run(() => remove(device))}>Push deaktivieren</button>}
        {(unavailable || error) && <button type="button" disabled={busy} onClick={() => void run(async () => { await refresh(); return ""; })}>Erneut prüfen</button>}
      </div>
      <p role="status" hidden={!busy && !message}>{busy ? "Einen Moment…" : message}</p>
      {error && <p role="alert">{error}</p>}
      <div className={styles.links}>
        <a href="/alerts">Alarme einrichten</a>
        <a href="#notifications">Versandzeiten und Regeln</a>
        <a href="#meldungen">Benachrichtigungsprotokoll</a>
      </div>
      <p className={styles.small}>Aktiviere für jeden Alarm den Push-Versand. Pushover funktioniert unabhängig davon. Bei paralleler Aktivierung können beide Dienste melden.</p>
    </section>
    {state && <section className={styles.card}>
      <h2>Verbundene Geräte ({state.config.devices.length})</h2>
      {!state.config.devices.length && <p>Für dein Konto ist noch kein Gerät registriert.</p>}
      {state.config.devices.map(item => <div key={item.id} className={styles.row}>
        <div><strong>{item.label}{item.id === state.local ? " · Dieses Gerät" : ""}</strong>
          <p>Seit {new Date(item.created_at).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" })}</p></div>
        {item.id !== state.local && <button type="button" disabled={busy} onClick={() => {
          if (confirm("Push auf diesem Gerät deaktivieren?")) void run(() => remove(item));
        }}>Entfernen</button>}
      </div>)}
      <p className={styles.small}>Beim Abmelden endet der Versand an dieses Gerät. „Überall abmelden“ trennt alle Geräte.</p>
    </section>}
  </div>;
}

"use client";

import { useRef } from "react";
import Link from "next/link";
import { BookOpen, ChartNoAxesCombined, ChevronRight, CircleHelp, Search, ShieldCheck, Wallet, X } from "lucide-react";
import { useBetaMode } from "@/components/beta-mode-provider";
import styles from "./journal-shell.module.css";

export function QuickStart() {
  const beta = useBetaMode();
  const dialog = useRef<HTMLDialogElement>(null);
  const links = [
    { href: "/market", icon: ChartNoAxesCombined, title: "Marktlage verstehen",
      detail: "Die Prozentzahl zeigt die Änderung zum letzten bestätigten Schlusskurs. Die Ampel bewertet den Trend über mehrere Handelstage." },
    { href: "/stocks", icon: Search, title: "Eine Aktie analysieren",
      detail: "Suche nach einem Namen oder Kürzel, etwa Apple oder AAPL. Wähle einen Treffer, um Kurs, Bewertung und Warnungen anzusehen." },
    beta ? { href: "/sell-check", icon: ShieldCheck, title: "Einen Einstieg prüfen",
      detail: "Gib eine Aktie, den Einstiegskurs und das Kaufdatum ein, um die Verkaufsregeln an diesem Beispiel zu prüfen." }
      : { href: "/portfolio#depotverwaltung", icon: Wallet, title: "Depot einrichten",
        detail: "Erfasse deine Positionen oder importiere einen Trade-Republic-Export. Auf der Übersicht siehst du dann Depotwert und fehlende Stopps." },
    { href: "/glossary", icon: BookOpen, title: "Kennzahlen nachschlagen",
      detail: "Was bedeuten RS-Rating, Marktbreite und Powertrend? Das Glossar erklärt die Begriffe und die Regeln für ihre Bewertung." },
  ];
  return <>
    <button className={styles.help} type="button" aria-label="Schnellstart öffnen" title="Schnellstart"
      aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
      <CircleHelp size={19}/><span>Schnellstart</span>
    </button>
    <dialog className={styles.guide} ref={dialog} aria-labelledby="guide-title"
      onClick={event => { if (event.target === dialog.current) dialog.current?.close(); }}>
      <div>
        <div className="flex items-center justify-between">
          <h2 id="guide-title">Schnellstart</h2>
          <button type="button" aria-label="Schnellstart schließen" onClick={() => dialog.current?.close()}><X size={20}/></button>
        </div>
        {links.map(({ href, icon: Icon, title, detail }) => <Link key={href} href={href} onClick={() => dialog.current?.close()}>
          <Icon size={20}/>
          <span><b>{title}</b>{detail}</span>
          <ChevronRight size={17}/>
        </Link>)}
      </div>
    </dialog>
  </>;
}

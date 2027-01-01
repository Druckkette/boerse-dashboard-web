"use client";

import { useState } from "react";
import { glossaryEntries, normalizeTerm } from "@/lib/glossary/index";

export default function GlossaryPage() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const query = normalizeTerm(search);
  const categories = [...new Set(glossaryEntries.map(entry => entry.category))];
  const visible = glossaryEntries.filter(entry => (!category || entry.category === category) && normalizeTerm(`${entry.label} ${entry.description}`).includes(query));
  return <section className="dashboard-section space-y-5" data-no-explanations>
    <div><h1 className="text-2xl font-semibold">Glossar</h1><p className="mt-2 max-w-3xl text-sm leading-6 text-[#526174]">Begriffe, Kennzahlen und Kriterien verständlich erklärt. Gestrichelt unterstrichene Begriffe öffnen ihre Erklärung beim Darüberfahren oder Antippen. Bei längeren Kriterien öffnet das Fragezeichen die Hilfe.</p></div>
    <div className="grid gap-3 md:grid-cols-2">
      <label className="text-sm font-medium">Begriff oder Erklärung suchen<input type="search" className="input-dark mt-1" value={search} onChange={event => setSearch(event.target.value)} placeholder="Zum Beispiel Deemer Ratio, ATR oder Closing Range" /></label>
      <label className="text-sm font-medium">Bereich<select className="input-dark mt-1" value={category} onChange={event => setCategory(event.target.value)}><option value="">Alle Bereiche</option>{categories.map(name => <option key={name}>{name}</option>)}</select></label>
    </div>
    <p role="status" className="text-sm text-[#526174]">{visible.length} von {glossaryEntries.length} Erklärungen</p>
    {!visible.length && <p>Keine passenden Begriffe gefunden. Versuche einen kürzeren Suchbegriff oder wähle alle Bereiche.</p>}
    <dl className="grid gap-4 lg:grid-cols-2">{[...visible].sort((a, b) => a.label.localeCompare(b.label, "de")).map(entry => <div key={entry.id} id={entry.id} className="scroll-mt-32 rounded-xl border border-[#dce5e9] bg-white p-4">
      <dt className="font-semibold text-[#172033]">{entry.label}</dt><dd className="mt-2 text-sm leading-6 text-[#526174]">{entry.description}<span className="mt-3 block text-xs text-[#687386]">{entry.category}</span></dd>
    </div>)}</dl>
  </section>;
}

"use client";

import { type ReactNode, Fragment, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CircleHelp } from "lucide-react";
import { findExplanation, inlineTerms } from "@/lib/glossary/index";
import styles from "./explanation.module.css";

export function Explanation({ label, text, term = false, iconOnly = false }: { label: string; text: string; term?: boolean; iconOnly?: boolean }) {
  const id = useId();
  const anchor = useRef<HTMLButtonElement>(null);
  const popup = useRef<HTMLSpanElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  function cancelClose() { if (timer.current) clearTimeout(timer.current); }
  function close() { cancelClose(); setOpen(false); setPinned(false); }
  function show() { cancelClose(); setOpen(true); }
  function delayClose() { if (!pinned) timer.current = setTimeout(() => setOpen(false), 150); }

  useLayoutEffect(() => {
    if (!open) return;
    function position() {
      if (!anchor.current || !popup.current) return;
      const a = anchor.current.getBoundingClientRect();
      const p = popup.current.getBoundingClientRect();
      const left = Math.max(12, Math.min(a.left, window.innerWidth - p.width - 12));
      const top = a.bottom + p.height + 12 <= window.innerHeight ? a.bottom + 8 : Math.max(12, a.top - p.height - 8);
      Object.assign(popup.current.style, { left: `${left}px`, top: `${top}px`, visibility: "visible" });
    }
    position();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    return () => { window.removeEventListener("resize", position); window.removeEventListener("scroll", position, true); };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !anchor.current?.contains(event.target) && !popup.current?.contains(event.target)) {
        setOpen(false); setPinned(false);
      }
    }
    function escape(event: KeyboardEvent) { if (event.key === "Escape") { setOpen(false); setPinned(false); } }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", dismiss); document.removeEventListener("keydown", escape); };
  }, [open]);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  return <span className={styles.help} data-explanation="true">
    {!term && !iconOnly && <span>{label}</span>}
    <button ref={anchor} type="button" className={term ? styles.term : styles.icon}
      aria-label={term ? undefined : `Erklärung zu ${label}`} aria-expanded={open} aria-controls={open ? id : undefined} aria-describedby={open ? id : undefined}
      onPointerEnter={event => { if (term && event.pointerType === "mouse") show(); }} onPointerLeave={term ? delayClose : undefined}
      onFocus={term ? show : undefined} onBlur={close}
      onClick={event => { event.preventDefault(); event.stopPropagation(); if (pinned) close(); else { show(); setPinned(true); } }}>
      {term ? label : <CircleHelp size={15} aria-hidden="true" />}
    </button>
    {open && createPortal(<span ref={popup} id={id} role="tooltip" className={styles.popup} onPointerEnter={cancelClose} onPointerLeave={term ? delayClose : undefined}>
      <strong>{label}</strong><span>{text}</span>
    </span>, document.body)}
  </span>;
}

export function GlossaryLabel({ text, explanation }: { text: string | number | null | undefined; explanation?: string }) {
  if (text == null) return null;
  const label = String(text);
  const entry = findExplanation(label);
  const help = [entry?.description, explanation && explanation !== entry?.description ? explanation : undefined].filter(Boolean).join("\n\n");
  if (!help) return <>{text}</>;
  return <Explanation label={label} text={help} term={!/\s/.test(label.trim())} />;
}

const pattern = new RegExp(`(?<![\\p{L}\\p{N}_])(${inlineTerms.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?![\\p{L}\\p{N}_])`, "gu");
export function GlossaryText({ text }: { text: string }) {
  return <>{text.split(pattern).map((part, i) => i % 2 ? <GlossaryLabel key={i} text={part} /> : <Fragment key={i}>{part}</Fragment>)}</>;
}


// A button inside an implicit label takes the label away from the input.
export function GlossaryField({ label, children, className = "block text-sm", labelClassName = "mb-1 block text-[var(--muted)]" }: {
  label: string;
  children: ReactNode;
  className?: string;
  labelClassName?: string;
}) {
  if (!findExplanation(label)) {
    return <label className={className}><span className={labelClassName}>{label}</span>{children}</label>;
  }
  return <div className={className}>
    <span className={labelClassName}><GlossaryLabel text={label} /></span>
    <label className="block"><span className="sr-only">{label}</span>{children}</label>
  </div>;
}

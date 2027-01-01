"use client";
import { useState } from "react";
import { ArrowDown, ArrowUp, GripVertical, RotateCcw } from "lucide-react";

const labels = {
  markets: "Trendampeln",
  balance: "Depotwert und Verlauf",
  focus: "Heute im Blick",
  positions: "Größte Positionen",
  sections: "Signale und Aufgaben",
};
export type ModuleKey = keyof typeof labels;
export const defaultOrder = Object.keys(labels) as ModuleKey[];
export function normalizeOrder(raw: unknown) {
  const valid = Array.isArray(raw)
    ? raw.filter((v): v is ModuleKey => defaultOrder.includes(v))
    : [];
  return Array.from(new Set([...valid, ...defaultOrder]));
}

export function ModuleEditor({
  order,
  visible,
  move,
  toggle,
  reset,
}: {
  order: ModuleKey[];
  visible: Record<ModuleKey, boolean>;
  move: (key: ModuleKey, to: number) => void;
  toggle: (key: ModuleKey) => void;
  reset: () => void;
}) {
  const [drag, setDrag] = useState<ModuleKey | null>(null);
  const [target, setTarget] = useState<number | null>(null);
  const [status, announce] = useState("");
  const count = order.filter((k) => visible[k]).length;
  function place(key: ModuleKey, to: number) {
    move(key, to);
    announce(labels[key] + " an Position " + (to + 1));
  }
  function stop() {
    setDrag(null);
    setTarget(null);
  }
  return (
    <section className="moduleEditor" aria-label="Startseite anpassen">
      <div className="between">
        <h3>Reihenfolge und Sichtbarkeit</h3>
        <button
          type="button"
          className="link"
          onClick={() => {
            reset();
            announce("Standardansicht wiederhergestellt");
          }}
        >
          <RotateCcw size={14} /> Zurücksetzen
        </button>
      </div>
      <p className="sub">
        <span className="desktop">
          Bereiche ziehen oder mit den Pfeilen verschieben.
        </span>
        <span className="mobileHint">
          Mit den Pfeilen verschiebst du die Bereiche.
        </span>
      </p>
      <ol>
        {order.map((key, i) => (
          <li
            key={key}
            data-over={target === i && key !== drag}
            data-drag={drag === key}
            onDragOver={(e) => {
              if (drag) {
                e.preventDefault();
                setTarget(i);
              }
            }}
            onDrop={(e) => {
              if (drag) {
                e.preventDefault();
                place(drag, i);
              }
              stop();
            }}
          >
            <span
              className="grip"
              aria-hidden="true"
              draggable
              onDragStart={(e) => {
                e.dataTransfer.effectAllowed = "move";
                e.dataTransfer.setData("text/plain", key);
                setDrag(key);
              }}
              onDragEnd={stop}
            >
              <GripVertical size={17} />
            </span>
            <span className="moduleLabel">{labels[key]}</span>
            <button
              type="button"
              className="icon"
              aria-label={labels[key] + " nach oben"}
              disabled={i === 0}
              onClick={() => place(key, i - 1)}
            >
              <ArrowUp size={16} />
            </button>
            <button
              type="button"
              className="icon"
              aria-label={labels[key] + " nach unten"}
              disabled={i === order.length - 1}
              onClick={() => place(key, i + 1)}
            >
              <ArrowDown size={16} />
            </button>
            <button
              className="pref"
              type="button"
              role="switch"
              aria-label={labels[key]}
              aria-checked={visible[key]}
              disabled={count === 1 && visible[key]}
              onClick={() => toggle(key)}
            >
              <i />
            </button>
          </li>
        ))}
      </ol>
      {count === 1 && <p className="sub">Ein Bereich bleibt sichtbar.</p>}
      <span role="status" className="sr-only">
        {status}
      </span>
    </section>
  );
}

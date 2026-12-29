import { useEffect, useMemo, useRef } from "react";
import type { Item, Place } from "./api";

interface Piece { text: string; from: number; items: string[] }

/** Cuts the text wherever a quote starts or ends. Positions count whole characters, the way Python does. */
function cut(text: string, items: Pick<Item, "id" | "places">[]): Piece[] {
  const letters = Array.from(text);
  const spots = items.flatMap((item) => item.places.map((place) => ({ id: item.id, place })));
  const edges = [...new Set([0, letters.length, ...spots.flatMap(({ place }) => place)])].sort((a, b) => a - b);
  return edges.slice(0, -1).map((from, index) => ({
    from,
    text: letters.slice(from, edges[index + 1]).join(""),
    items: [...new Set(spots.filter(({ place }: { place: Place }) => place[0] <= from && from < place[1]).map(({ id }) => id))],
  }));
}

export function Brief({ text, items, chosen, onChoose }: { text: string; items: Pick<Item, "id" | "places">[]; chosen: string; onChoose: (id: string) => void }) {
  const pieces = useMemo(() => cut(text, items), [text, items]);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const lit = box.current?.querySelector<HTMLElement>(".lit");
    if (!lit || !box.current) return;
    // Scrolls inside the brief only, so the page itself stays still.
    const area = box.current;
    const top = lit.getBoundingClientRect().top - area.getBoundingClientRect().top;
    if (top < 0 || top > area.clientHeight - 80) area.scrollTop += top - area.clientHeight / 3;
  }, [chosen]);
  return (
    // The box scrolls, so it must be reachable by keyboard.
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <div className="brief" ref={box} tabIndex={0} role="region" aria-label="The client's brief">
      {pieces.map((piece) => {
        if (piece.items.length === 0) return <span key={piece.from}>{piece.text}</span>;
        const lit = piece.items.includes(chosen);
        // Choosing the same words again moves to the next item that uses them.
        const next = piece.items[(piece.items.indexOf(chosen) + 1) % piece.items.length] ?? "";
        return (
          <mark key={piece.from} className={lit ? "lit" : ""} onClick={() => onChoose(next)}>{piece.text}</mark>
        );
      })}
    </div>
  );
}

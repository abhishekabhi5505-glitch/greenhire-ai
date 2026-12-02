"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, closestCorners, useDroppable, useSensor, useSensors,
  type DragEndEvent, type DragOverEvent, type DragStartEvent,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { BellRing, GripVertical } from "lucide-react";
import { send } from "@/lib/api";
import type { AppCard, Board as BoardT, Stage } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

type Cols = Record<Stage, AppCard[]>;
const toCols = (b: BoardT) => Object.fromEntries(b.columns.map((c) => [c.stage, c.cards])) as Cols;
const fmt = (d: string) => new Date(d).toLocaleDateString(undefined, { day: "numeric", month: "short" });

function CardBody({ card, stages, onMove, dragHandle }: {
  card: AppCard; stages: { stage: Stage; label: string }[]; onMove?: (s: Stage) => void; dragHandle?: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-border bg-surface p-3 text-sm shadow-sm">
      <div className="flex items-start gap-1.5">
        {dragHandle}
        <div className="min-w-0 flex-1">
          <Link href={`/applications/${card.id}`} className="block font-medium leading-snug hover:text-primary">{card.job_title}</Link>
          <p className="truncate text-xs text-muted">{card.company_name}</p>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-1">
        {card.follow_up_due && <Badge tone="warning"><BellRing className="size-3" aria-hidden />Follow up</Badge>}
        {!card.follow_up_due && card.follow_up_at && <Badge>Follow up {fmt(card.follow_up_at)}</Badge>}
        {card.job_status === "expired" || card.job_status === "removed" ? <Badge tone="danger">Job {card.job_status}</Badge> : null}
        {card.job_status === "closing_soon" && <Badge tone="warning">Closing soon</Badge>}
        {card.applied_at && <Badge tone="info">Applied {fmt(card.applied_at)}</Badge>}
      </div>
      {onMove && (
        <label className="mt-2 block">
          <span className="sr-only">Move {card.job_title} to</span>
          <select value={card.stage} onChange={(e) => onMove(e.target.value as Stage)}
            className="h-7 w-full max-w-full min-w-0 rounded-md border border-border bg-surface px-1.5 text-xs text-muted">
            {stages.map((s) => <option key={s.stage} value={s.stage}>{s.label}</option>)}
          </select>
        </label>
      )}
    </div>
  );
}

function SortableCard(props: { card: AppCard; stages: { stage: Stage; label: string }[]; onMove: (s: Stage) => void }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: props.card.id });
  return (
    <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn(isDragging && "opacity-40")} data-card={props.card.id}>
      <CardBody {...props} dragHandle={
        <button type="button" {...attributes} {...listeners} aria-label={`Drag ${props.card.job_title}`}
          className="-ml-1 mt-0.5 cursor-grab touch-none rounded p-0.5 text-muted hover:bg-surface-2 active:cursor-grabbing">
          <GripVertical className="size-4" aria-hidden />
        </button>} />
    </li>
  );
}

function Column({ stage, label, closed, cards, stages, onMove }: {
  stage: Stage; label: string; closed: boolean; cards: AppCard[]; stages: { stage: Stage; label: string }[];
  onMove: (id: string, s: Stage) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: `col:${stage}` });
  return (
    <section aria-label={label} data-stage={stage}
      className={cn("flex w-64 shrink-0 flex-col rounded-xl border border-border bg-surface-2/60", isOver && "ring-2 ring-primary/30")}>
      <header className="flex items-center justify-between px-3 py-2">
        <h2 className={cn("text-xs font-semibold uppercase tracking-wide", closed ? "text-muted" : "text-foreground")}>{label}</h2>
        <span className="text-xs text-muted">{cards.length}</span>
      </header>
      <SortableContext id={stage} items={cards.map((c) => c.id)} strategy={verticalListSortingStrategy}>
        <ul ref={setNodeRef} className="flex min-h-24 flex-1 flex-col gap-2 px-2 pb-2">
          {cards.map((c) => <SortableCard key={c.id} card={c} stages={stages} onMove={(s) => onMove(c.id, s)} />)}
          {!cards.length && <li className="rounded-lg border border-dashed border-border p-3 text-center text-xs text-muted">Drop here</li>}
        </ul>
      </SortableContext>
    </section>
  );
}

export function KanbanBoard({ board, onChange, onError }: {
  board: BoardT; onChange: (b: BoardT) => void; onError: (m: string) => void;
}) {
  const [cols, setCols] = useState<Cols>(() => toCols(board));
  const [active, setActive] = useState<AppCard | null>(null);
  useEffect(() => setCols(toCols(board)), [board]);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));
  const stages = board.columns.map((c) => ({ stage: c.stage, label: c.label }));

  const find = (id: string): Stage | undefined => {
    if (id.startsWith("col:")) return id.slice(4) as Stage;
    return (Object.keys(cols) as Stage[]).find((s) => cols[s].some((c) => c.id === id));
  };

  async function persist(id: string, stage: Stage, position?: number) {
    try { onChange(await send<BoardT>(`/applications/${id}/move`, "POST", { stage, position })); }
    catch (e) { onError((e as Error).message); setCols(toCols(board)); }
  }

  function onDragStart(e: DragStartEvent) {
    const s = find(String(e.active.id));
    setActive(s ? cols[s].find((c) => c.id === e.active.id) ?? null : null);
  }

  function onDragOver(e: DragOverEvent) {
    const from = find(String(e.active.id)), to = e.over ? find(String(e.over.id)) : undefined;
    if (!from || !to || from === to) return;
    setCols((prev) => {
      const card = prev[from].find((c) => c.id === e.active.id)!;
      const overIdx = prev[to].findIndex((c) => c.id === e.over!.id);
      const next = [...prev[to]];
      next.splice(overIdx < 0 ? next.length : overIdx, 0, { ...card, stage: to });
      return { ...prev, [from]: prev[from].filter((c) => c.id !== card.id), [to]: next };
    });
  }

  function onDragEnd(e: DragEndEvent) {
    setActive(null);
    const id = String(e.active.id);
    const stage = find(id);
    if (!stage || !e.over) return setCols(toCols(board));
    const list = cols[stage];
    const from = list.findIndex((c) => c.id === id);
    const overIdx = list.findIndex((c) => c.id === e.over!.id);
    const to = overIdx < 0 ? from : overIdx;
    const original = board.columns.find((c) => c.stage === stage)!.cards.findIndex((c) => c.id === id);
    if (original === to && original >= 0) return;
    const reordered = [...list];
    reordered.splice(to, 0, reordered.splice(from, 1)[0]);
    setCols({ ...cols, [stage]: reordered });
    persist(id, stage, to);
  }

  function moveBySelect(id: string, stage: Stage) { persist(id, stage); }

  return (
    <DndContext sensors={sensors} collisionDetection={closestCorners} onDragStart={onDragStart} onDragOver={onDragOver}
      onDragEnd={onDragEnd} onDragCancel={() => { setActive(null); setCols(toCols(board)); }}>
      {/* Quick jump to a stage, so cards far to the right are easy to reach on a phone */}
      <nav aria-label="Jump to a stage" className="mb-3 flex flex-wrap gap-1.5">
        {board.columns.filter((c) => (cols[c.stage] ?? []).length).map((c) => (
          <button key={c.stage} type="button" onClick={() => document.querySelector(`section[data-stage=${c.stage}]`)
            ?.scrollIntoView({ behavior: "smooth", inline: "start", block: "nearest" })}
            className="rounded-full border border-border bg-surface px-2.5 py-0.5 text-xs hover:bg-surface-2">
            {c.label} <span className="text-muted">{cols[c.stage].length}</span>
          </button>
        ))}
      </nav>
      <div className="relative -mx-4 flex gap-3 overflow-x-auto px-4 pb-4 sm:mx-0 sm:px-0">
        {board.columns.map((c) => (
          <Column key={c.stage} stage={c.stage} label={c.label} closed={c.closed} cards={cols[c.stage] ?? []}
            stages={stages} onMove={moveBySelect} />
        ))}
      </div>
      <DragOverlay>{active ? <CardBody card={active} stages={stages} /> : null}</DragOverlay>
    </DndContext>
  );
}

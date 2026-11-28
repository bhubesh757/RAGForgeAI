import { Plus, Search } from "lucide-react";
import { useMemo, useState, type DragEvent } from "react";

import { Input } from "@/components/ui/input";
import { PALETTE_DRAG_MIME } from "@/config/constants";
import { CATEGORY_LABELS, CATEGORY_ORDER } from "@/features/flow-builder/categories";
import type { NodeDefinition } from "@/types/api";

interface NodePaletteProps {
  definitions: NodeDefinition[];
  /** Keyboard/click alternative to drag-and-drop. */
  onAdd: (definition: NodeDefinition) => void;
}

/** Searchable, categorized list of node types. Drag onto the canvas or press Add. */
export function NodePalette({ definitions, onAdd }: NodePaletteProps) {
  const [query, setQuery] = useState("");

  const groups = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const matches = definitions.filter(
      (d) =>
        !needle ||
        d.display_name.toLowerCase().includes(needle) ||
        d.description.toLowerCase().includes(needle) ||
        d.type.toLowerCase().includes(needle),
    );
    return CATEGORY_ORDER.map((category) => ({
      category,
      items: matches.filter((d) => d.category === category),
    })).filter((group) => group.items.length > 0);
  }, [definitions, query]);

  const onDragStart = (event: DragEvent, definition: NodeDefinition) => {
    event.dataTransfer.setData(PALETTE_DRAG_MIME, definition.type);
    event.dataTransfer.effectAllowed = "move";
  };

  return (
    <aside aria-label="Node palette" className="flex h-full flex-col gap-3 overflow-hidden p-3">
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground"
          aria-hidden
        />
        <Input
          aria-label="Search nodes"
          placeholder="Search nodes"
          className="pl-8"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto">
        {groups.length === 0 ? (
          <p className="px-1 text-sm text-muted-foreground">No nodes match “{query}”.</p>
        ) : null}
        {groups.map((group) => (
          <section key={group.category} aria-label={CATEGORY_LABELS[group.category]}>
            <h3 className="mb-1.5 px-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
              {CATEGORY_LABELS[group.category]}
            </h3>
            <ul className="space-y-1.5">
              {group.items.map((definition) => (
                <li
                  key={definition.type}
                  draggable
                  onDragStart={(e) => onDragStart(e, definition)}
                  className="group flex cursor-grab items-start gap-2 rounded-md border border-border bg-surface p-2 shadow-sm active:cursor-grabbing"
                >
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium">{definition.display_name}</div>
                    <p className="line-clamp-2 text-xs text-muted-foreground">
                      {definition.description}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onAdd(definition)}
                    aria-label={`Add ${definition.display_name}`}
                    className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <Plus className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </aside>
  );
}

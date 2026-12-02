import type { QueryClient, QueryKey } from '@tanstack/react-query';
import { toast } from 'sonner';

// Deletes wait a few seconds behind an "Undo" bar: the thing disappears from the screen at once,
// and only when the bar runs out is it deleted on the server. Undo puts it back and nothing is
// sent. If the app is closed inside the window, nothing is deleted.
export const UNDO_MS = 5000;

interface DeleteWithUndo {
  message: string;
  undoLabel: string;
  // Takes it off the screen now.
  hide: () => void;
  // Puts it back: after Undo, or when the delete fails.
  restore: () => void;
  // The real delete, sent when the bar runs out.
  commit: () => Promise<unknown>;
  onError?: (error: unknown) => void;
  delayMs?: number;
}

export function deleteWithUndo({ message, undoLabel, hide, restore, commit, onError, delayMs = UNDO_MS }: DeleteWithUndo) {
  hide();
  let undone = false;
  const timer = setTimeout(() => {
    if (undone) return;
    commit().catch((error) => {
      restore();
      onError?.(error);
    });
  }, delayMs);
  toast(message, {
    duration: delayMs,
    action: {
      label: undoLabel,
      onClick: () => {
        undone = true;
        clearTimeout(timer);
        restore();
      },
    },
  });
}

// Takes one record (by id) out of every cached answer under `key`, whatever its shape: a list,
// { items: [...] }, { outfits: [...] }, or pages of them. Restoring is a refetch.
export function dropFromCaches(queryClient: QueryClient, key: QueryKey, id: string) {
  void queryClient.cancelQueries({ queryKey: key });
  queryClient.setQueriesData({ queryKey: key }, (old: unknown) => without(old, id, 0));
}

function without(value: unknown, id: string, depth: number): unknown {
  if (depth > 4 || value == null || typeof value !== 'object') return value;
  if (Array.isArray(value)) {
    const kept = value.filter((entry) => !(entry && typeof entry === 'object' && (entry as { id?: unknown }).id === id));
    const next = kept.map((entry) => without(entry, id, depth + 1));
    const changed = kept.length !== value.length || next.some((entry, i) => entry !== kept[i]);
    return changed ? next : value;
  }
  let changed = false;
  const copy: Record<string, unknown> = {};
  for (const [field, inner] of Object.entries(value)) {
    // Only lists inside are searched (items, outfits, pages); other fields are left alone.
    const next = Array.isArray(inner) ? without(inner, id, depth + 1) : inner;
    if (next !== inner) changed = true;
    copy[field] = next;
  }
  if (!changed) return value;
  if (typeof copy.total === 'number' && Array.isArray(copy.items) && Array.isArray((value as { items?: unknown[] }).items)) {
    copy.total = Math.max(0, (copy.total as number) - ((value as { items: unknown[] }).items.length - (copy.items as unknown[]).length));
  }
  return copy;
}

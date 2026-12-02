'use client';

import { useQueryClient } from '@tanstack/react-query';
import { useTranslations } from 'next-intl';
import { toast } from 'sonner';
import { getErrorMessage } from '@/lib/api';
import { invalidateOutfitCaches } from '@/lib/hooks/cache-invalidation';
import { useDeleteCollection } from '@/lib/hooks/use-collections';
import { useDeleteItem } from '@/lib/hooks/use-items';
import { useDeleteOutfit } from '@/lib/hooks/use-outfits';
import { queryKeys } from '@/lib/hooks/query-keys';
import { deleteWithUndo, dropFromCaches } from '@/lib/undo';

// A piece of clothing, a look or a collection deleted with a few seconds to Undo (see lib/undo).

export function useDeleteItemWithUndo() {
  const queryClient = useQueryClient();
  const remove = useDeleteItem();
  const tc = useTranslations('common');
  return (id: string, message: string, failed: string) =>
    deleteWithUndo({
      message,
      undoLabel: tc('undo'),
      hide: () => dropFromCaches(queryClient, queryKeys.items.all, id),
      restore: () => queryClient.invalidateQueries({ queryKey: queryKeys.items.all }),
      commit: () => remove.mutateAsync(id),
      onError: (error) => toast.error(getErrorMessage(error, failed)),
    });
}

export function useDeleteOutfitWithUndo() {
  const queryClient = useQueryClient();
  const remove = useDeleteOutfit();
  const tc = useTranslations('common');
  return (id: string, message: string, failed: string) =>
    deleteWithUndo({
      message,
      undoLabel: tc('undo'),
      hide: () => {
        for (const key of [queryKeys.outfits.all, queryKeys.calendarOutfits.all, queryKeys.pendingOutfits.all]) {
          dropFromCaches(queryClient, key, id);
        }
      },
      restore: () => invalidateOutfitCaches(queryClient, id),
      commit: () => remove.mutateAsync(id),
      onError: (error) => toast.error(getErrorMessage(error, failed)),
    });
}

export function useDeleteCollectionWithUndo() {
  const queryClient = useQueryClient();
  const remove = useDeleteCollection();
  const tc = useTranslations('common');
  return (id: string, message: string, failed: string) =>
    deleteWithUndo({
      message,
      undoLabel: tc('undo'),
      hide: () => dropFromCaches(queryClient, queryKeys.collections.all, id),
      restore: () => {
        queryClient.invalidateQueries({ queryKey: queryKeys.collections.all });
        queryClient.invalidateQueries({ queryKey: queryKeys.everyCollection });
      },
      commit: () => remove.mutateAsync(id),
      onError: (error) => toast.error(getErrorMessage(error, failed)),
    });
}

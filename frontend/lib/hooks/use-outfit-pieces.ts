'use client';

import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useSession } from 'next-auth/react';
import { api } from '@/lib/api';
import { invalidateItemCaches } from '@/lib/hooks/cache-invalidation';
import { queryKeys } from '@/lib/hooks/query-keys';
import { applySessionToken } from '@/lib/hooks/use-session-token';
import type { DetectedGarment } from '@/lib/hooks/use-split';

// An outfit photo becomes one item per piece (our fork; see backend/app/api/outfit_photo.py).
export function useOutfitPieces() {
  const queryClient = useQueryClient();
  const { data: session } = useSession();
  return useMutation({
    meta: { toastsOwnErrors: true },
    mutationFn: async ({ itemId, pieces, catalogue }: { itemId: string; pieces: DetectedGarment[]; catalogue: boolean }) => {
      applySessionToken(session);
      return api.post<{ source_id: string; item_ids: string[] }>(`/items/${itemId}/outfit-pieces`, {
        pieces: pieces.map(({ left, top, width, height, type, colors }) => ({ left, top, width, height, type, colors })),
        catalogue,
      });
    },
    onSuccess: (_, { itemId }) => {
      invalidateItemCaches(queryClient, itemId);
      queryClient.invalidateQueries({ queryKey: queryKeys.taggingProgress });
    },
  });
}

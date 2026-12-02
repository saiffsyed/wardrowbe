'use client';

import { Loader2 } from 'lucide-react';
import { useTranslations } from 'next-intl';
import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Switch } from '@/components/ui/switch';
import { getErrorMessage } from '@/lib/api';
import { useOutfitPieces } from '@/lib/hooks/use-outfit-pieces';
import { useGarmentDetection } from '@/lib/hooks/use-split';
import { useColorLabel, useTypeLabel } from '@/lib/hooks/use-translated-constants';
import { normalizeColor } from '@/lib/colors';
import type { Item } from '@/lib/types';

// After a photo is added: if it shows more than one garment (a mirror selfie), offer to add each
// piece as its own item, with a catalogue photo made of each. Shows nothing otherwise.
export function OutfitPiecesCheck({ item, onDone }: { item: Item; onDone: () => void }) {
  const t = useTranslations('wardrobe.closet.outfitPieces');
  const typeLabel = useTypeLabel();
  const colorLabel = useColorLabel();
  const detection = useGarmentDetection(item.id, true);
  const add = useOutfitPieces();
  const garments = detection.data?.garments ?? [];
  const [ticked, setTicked] = useState<Set<number>>(new Set());
  const [catalogue, setCatalogue] = useState(true);

  useEffect(() => {
    if (detection.isError || (detection.isSuccess && garments.length < 2)) onDone();
    if (detection.isSuccess) setTicked(new Set(garments.map((_, i) => i)));
    // Once, when the detection answers.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detection.status]);

  if (!detection.isSuccess || garments.length < 2) return null;

  const chosen = garments.filter((_, i) => ticked.has(i));
  const photo = item.medium_url || item.image_url;

  const confirm = () =>
    add.mutate(
      { itemId: item.id, pieces: chosen, catalogue },
      {
        onSuccess: (result) => {
          toast.success(t('added', { count: result.item_ids.length }));
          onDone();
        },
        onError: (error) => toast.error(getErrorMessage(error, t('failed'))),
      }
    );

  return (
    <Dialog open onOpenChange={(open) => !open && !add.isPending && onDone()}>
      <DialogContent className="max-h-[90dvh] max-w-md overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('title', { count: garments.length })}</DialogTitle>
          <DialogDescription className="sr-only">{t('title', { count: garments.length })}</DialogDescription>
        </DialogHeader>

        <div className="photo-ground mx-auto flex h-48 w-36 items-center justify-center overflow-hidden rounded-xl border">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={photo} alt="" className="h-full w-full object-contain p-1" />
        </div>

        <ul className="divide-y rounded-xl border">
          {garments.map((g, i) => {
            const colour = g.colors[0] ? normalizeColor(g.colors[0]) : null;
            return (
              <li key={i}>
                <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5 text-sm">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-[hsl(var(--primary))]"
                    checked={ticked.has(i)}
                    onChange={(event) =>
                      setTicked((previous) => {
                        const next = new Set(previous);
                        if (event.target.checked) next.add(i);
                        else next.delete(i);
                        return next;
                      })
                    }
                  />
                  <span className="flex-1 font-medium">{typeLabel(g.type)}</span>
                  {colour && <span className="text-muted-foreground">{colorLabel(colour)}</span>}
                </label>
              </li>
            );
          })}
        </ul>

        <label className="flex items-center justify-between gap-3 rounded-xl border px-3 py-2.5 text-sm">
          <span className="font-medium">{t('catalogue')}</span>
          <Switch checked={catalogue} onCheckedChange={setCatalogue} />
        </label>

        <Button type="button" className="w-full" disabled={chosen.length === 0 || add.isPending} onClick={confirm}>
          {add.isPending && <Loader2 className="mr-1.5 h-4 w-4 animate-spin" aria-hidden="true" />}
          {t('add', { count: chosen.length })}
        </Button>
        <Button type="button" variant="ghost" className="w-full" disabled={add.isPending} onClick={onDone}>
          {t('keepOne')}
        </Button>
      </DialogContent>
    </Dialog>
  );
}

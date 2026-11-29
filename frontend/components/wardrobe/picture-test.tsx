'use client';

import { Loader2, Scale } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import { useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { DropdownMenuItem } from '@/components/ui/dropdown-menu';
import { getErrorMessage } from '@/lib/api';
import { useAIUsage } from '@/lib/hooks/use-ai-usage';
import { useDropCataloguePhoto, useUseCataloguePhoto } from '@/lib/hooks/use-catalogue-photo';
import { usePictureTest, type PictureTest } from '@/lib/hooks/use-picture-test';
import type { Item } from '@/lib/types';

// The ⋯ menu entry, for the household's owner only.
export function PictureTestMenuItem({ onSelect }: { onSelect: () => void }) {
  const t = useTranslations('wardrobe.closet.pictureTest');
  const { data } = useAIUsage();
  if (!data?.allowed) return null;
  return (
    <DropdownMenuItem onSelect={onSelect}>
      <Scale className="mr-2 h-4 w-4" />
      {t('menu')}
    </DropdownMenuItem>
  );
}

function euros(amount: number, locale: string) {
  return new Intl.NumberFormat(locale, { style: 'currency', currency: 'EUR', maximumFractionDigits: 3 }).format(amount);
}

// The own photo beside the same catalogue photo made three ways, each with what it cost.
// "Use" makes that one the main photo; the others are dropped.
export function PictureTestDialog({ item, open, onOpenChange }: { item: Item; open: boolean; onOpenChange: (open: boolean) => void }) {
  const t = useTranslations('wardrobe.closet.pictureTest');
  const locale = useLocale();
  const run = usePictureTest();
  const use = useUseCataloguePhoto();
  const drop = useDropCataloguePhoto();
  const [result, setResult] = useState<PictureTest | null>(null);
  const resultRef = useRef<PictureTest | null>(null);
  resultRef.current = result;

  useEffect(() => {
    if (!open) return;
    setResult(null);
    run.mutate(item.id, {
      onSuccess: setResult,
      onError: (error) => {
        toast.error(getErrorMessage(error, t('failed')));
        onOpenChange(false);
      },
    });
    // One comparison per opening.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const dropAll = (keep?: string) => {
    for (const v of resultRef.current?.variants ?? []) {
      if (v.draft_id && v.draft_id !== keep) drop.mutate({ itemId: item.id, draftId: v.draft_id });
    }
  };

  const close = () => {
    dropAll();
    onOpenChange(false);
  };

  const choose = (draftId: string) =>
    use.mutate(
      { itemId: item.id, draftId },
      {
        onSuccess: () => {
          dropAll(draftId);
          toast.success(t('saved'));
          onOpenChange(false);
        },
        onError: (error) => toast.error(getErrorMessage(error, t('failed'))),
      }
    );

  const working = run.isPending || (open && !result);
  const message =
    result && result.status !== 'ready' ? { ai_disabled: t('aiDisabled'), over_limit: t('overLimit') }[result.status] : null;
  const own = item.medium_url || item.image_url;

  return (
    <Dialog open={open} onOpenChange={(next) => (next ? onOpenChange(true) : !use.isPending && close())}>
      <DialogContent className="max-h-[90dvh] max-w-md overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('title')}</DialogTitle>
          <DialogDescription className="sr-only">{t('title')}</DialogDescription>
        </DialogHeader>

        {working && (
          <div className="flex flex-col items-center gap-3 py-10" role="status">
            <Loader2 className="h-7 w-7 animate-spin text-primary" aria-hidden="true" />
            <p className="text-sm font-medium">{t('working')}</p>
          </div>
        )}

        {!working && message && <p className="py-4 text-sm">{message}</p>}

        {!working && result?.status === 'ready' && (
          <div className="grid grid-cols-2 gap-2">
            <figure className="space-y-1">
              <div className="photo-ground aspect-[3/4] overflow-hidden rounded-xl border">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={own} alt="" className="h-full w-full object-contain" />
              </div>
              <figcaption className="text-xs font-semibold">{t('mine')}</figcaption>
            </figure>
            {result.variants.map((v) => (
              <figure key={v.variant} className="space-y-1">
                <div className="photo-ground flex aspect-[3/4] items-center justify-center overflow-hidden rounded-xl border">
                  {v.preview ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={v.preview} alt="" className="h-full w-full object-contain" />
                  ) : (
                    <span className="text-xs text-muted-foreground">{t('noPicture')}</span>
                  )}
                </div>
                <figcaption className="flex items-center justify-between gap-1 text-xs">
                  <span className="min-w-0">
                    <span className="block font-semibold">{t(v.variant)}</span>
                    {v.cost_eur != null && <span className="block text-muted-foreground">{euros(v.cost_eur, locale)}</span>}
                  </span>
                  {v.draft_id && (
                    <Button type="button" size="sm" variant="outline" className="h-7 px-2.5 text-xs" disabled={use.isPending} onClick={() => choose(v.draft_id!)}>
                      {t('use')}
                    </Button>
                  )}
                </figcaption>
              </figure>
            ))}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

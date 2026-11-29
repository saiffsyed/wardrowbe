'use client';

import { useState } from 'react';
import Image from 'next/image';
import { Trash2 } from 'lucide-react';
import { useTranslations } from 'next-intl';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { getErrorMessage } from '@/lib/api';
import { useDeleteLabelPhoto, useLabelPhotos } from '@/lib/hooks/use-label-scan';
import { deleteWithUndo } from '@/lib/undo';

// The photos kept of an item's labels. Tapping one opens it large enough to read, with the
// option to remove it.
export function LabelPhotos({ itemId }: { itemId: string }) {
  const t = useTranslations('wardrobe.closet.labelScan');
  const { data: photos } = useLabelPhotos(itemId);
  const remove = useDeleteLabelPhoto();
  const tc = useTranslations('common');
  const [openId, setOpenId] = useState<string | null>(null);
  // Deleted but still inside their Undo window.
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const shown = photos?.filter((photo) => !hidden.has(photo.id));
  const openIndex = shown?.findIndex((photo) => photo.id === openId) ?? -1;
  const openPhoto = openIndex >= 0 ? shown![openIndex] : null;

  const deletePhoto = (photoId: string) => {
    const keep = (on: boolean) =>
      setHidden((previous) => {
        const next = new Set(previous);
        if (on) next.add(photoId);
        else next.delete(photoId);
        return next;
      });
    deleteWithUndo({
      message: t('photoDeleted'),
      undoLabel: tc('undo'),
      hide: () => {
        keep(true);
        setOpenId(null);
      },
      restore: () => keep(false),
      commit: () => remove.mutateAsync({ itemId, photoId }),
      onError: (error) => toast.error(getErrorMessage(error, t('removeFailed'))),
    });
  };

  if (!shown?.length) return null;

  return (
    <div className="space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">{t('photos')}</h3>
      <ul className="flex gap-2 overflow-x-auto">
        {shown.map((photo, index) => (
          <li key={photo.id} className="shrink-0">
            <button
              type="button"
              aria-label={t('openPhoto', { number: index + 1 })}
              className="relative block h-16 w-16 overflow-hidden rounded-md border bg-muted"
              onClick={() => setOpenId(photo.id)}
            >
              <Image src={photo.thumbnail_url} alt="" fill className="object-cover" sizes="64px" />
            </button>
          </li>
        ))}
      </ul>

      <Dialog open={!!openPhoto} onOpenChange={(open) => !open && setOpenId(null)}>
        <DialogContent className="max-h-[90dvh] max-w-md overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('photoNumber', { number: openIndex + 1 })}</DialogTitle>
            <DialogDescription className="sr-only">{t('photos')}</DialogDescription>
          </DialogHeader>
          {openPhoto && (
            <>
              {/* Shown at its own proportions, which next/image would need told in advance. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={openPhoto.image_url}
                alt={t('photoNumber', { number: openIndex + 1 })}
                className="w-full rounded-md"
              />
              <div className="flex justify-end">
                <Button
                  type="button"
                  variant="ghost"
                  className="gap-1.5 text-destructive hover:text-destructive"
                  disabled={remove.isPending}
                  onClick={() => deletePhoto(openPhoto.id)}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  {t('deletePhoto')}
                </Button>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

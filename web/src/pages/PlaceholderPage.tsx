import { Card } from '@/components/ui';

/** Screens scheduled for later phases (CLAUDE.md §11); the route exists so navigation is honest. */
export function PlaceholderPage({ title, description }: { title: string; description: string }) {
  return (
    <div className="max-w-2xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold text-navy">{title}</h1>
        <p className="mt-1 text-xs text-slate">{description}</p>
      </div>
      <Card className="p-6">
        <p className="text-sm font-medium text-ink">Not built yet</p>
        <p className="mt-1 text-xs leading-relaxed text-slate">
          This screen is planned for a later phase. The appraisal workspace, the offer waterfall and
          the certificate flow are live today.
        </p>
      </Card>
    </div>
  );
}

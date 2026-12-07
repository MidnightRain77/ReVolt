import { useEffect, useRef, useState } from 'react';
import { ApiError } from '@/api/client';
import { useAppraise, useUploadCsvEvidence, useUploadJsonEvidence } from '@/api/queries';
import { Button, ErrorNote, Field, Spinner, inputClass } from '@/components/ui';
import { cx } from '@/lib/cx';

type Tab = 'csv' | 'obd' | 'partner' | 'service' | 'recall';

const TABS: { id: Tab; label: string }[] = [
  { id: 'csv', label: 'Charging CSV' },
  { id: 'obd', label: 'OBD snapshot' },
  { id: 'partner', label: 'Partner score' },
  { id: 'service', label: 'Service history' },
  { id: 'recall', label: 'Recall' },
];

const SERVICE_TEMPLATE = `{
  "visits": [
    { "visited_at": "2025-09-14", "soce_pct": 91.2, "odometer_miles": 24800 }
  ]
}`;

const RECALL_TEMPLATE = `{
  "campaign": "NHTSA 24V-123",
  "open": true,
  "component": "Battery"
}`;

function parseJson(text: string): { ok: true; value: unknown } | { ok: false; error: string } {
  try {
    return { ok: true, value: JSON.parse(text) };
  } catch (error) {
    return { ok: false, error: error instanceof Error ? error.message : 'Invalid JSON' };
  }
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.errors.length > 0) {
      return error.errors
        .map((item) => `${item.field ? `${item.field}: ` : ''}${item.message}`)
        .join(' · ');
    }
    return error.message;
  }
  return error instanceof Error ? error.message : 'Upload failed';
}

export function EvidenceDrawer({
  vin,
  open,
  onClose,
}: {
  vin: string;
  open: boolean;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>('csv');
  const [file, setFile] = useState<File | null>(null);
  const [soce, setSoce] = useState('94.5');
  const [voltages, setVoltages] = useState('3.69, 3.70, 3.71, 3.70, 3.70, 3.69');
  const [packTemp, setPackTemp] = useState('24');
  const [score, setScore] = useState('91');
  const [vendor, setVendor] = useState('Mock vendor report');
  const [serviceJson, setServiceJson] = useState(SERVICE_TEMPLATE);
  const [recallJson, setRecallJson] = useState(RECALL_TEMPLATE);
  const [error, setError] = useState<string | null>(null);

  const closeButton = useRef<HTMLButtonElement>(null);
  const uploadCsv = useUploadCsvEvidence(vin);
  const uploadJson = useUploadJsonEvidence(vin);
  const appraise = useAppraise(vin);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    closeButton.current?.focus();
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const busy = uploadCsv.isPending || uploadJson.isPending || appraise.isPending;

  async function submit() {
    setError(null);
    try {
      if (tab === 'csv') {
        if (!file) {
          setError('Choose a charging CSV first.');
          return;
        }
        await uploadCsv.mutateAsync(file);
      } else if (tab === 'obd') {
        const parsed = voltages
          .split(',')
          .map((value) => Number(value.trim()))
          .filter((value) => Number.isFinite(value));
        await uploadJson.mutateAsync({
          type: 'OBD_SNAPSHOT',
          payload: {
            soce_pct: Number(soce),
            cell_voltages_v: parsed,
            pack_temp_c: Number(packTemp),
          },
          sourceLabel: 'appraiser upload',
        });
      } else if (tab === 'partner') {
        await uploadJson.mutateAsync({
          type: 'PARTNER_SCORE',
          payload: { score_pct: Number(score), vendor },
          sourceLabel: vendor,
        });
      } else if (tab === 'service') {
        const parsed = parseJson(serviceJson);
        if (!parsed.ok) {
          setError(parsed.error);
          return;
        }
        await uploadJson.mutateAsync({
          type: 'SERVICE_HISTORY',
          payload: parsed.value,
          sourceLabel: 'service history upload',
        });
      } else {
        const parsed = parseJson(recallJson);
        if (!parsed.ok) {
          setError(parsed.error);
          return;
        }
        await uploadJson.mutateAsync({
          type: 'RECALL',
          payload: parsed.value,
          sourceLabel: 'recall upload',
        });
      }
      // New evidence only changes the score once the appraisal is re-run.
      await appraise.mutateAsync();
      onClose();
    } catch (cause) {
      setError(errorMessage(cause));
    }
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button
        type="button"
        aria-label="Close evidence drawer"
        className="absolute inset-0 bg-navy/30"
        onClick={onClose}
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="evidence-title"
        className="relative flex h-full w-full max-w-md flex-col bg-white shadow-pop"
      >
        <div className="flex items-start justify-between border-b border-slate/15 px-4 py-3">
          <div>
            <h2 id="evidence-title" className="text-sm font-semibold text-navy">
              Upload evidence
            </h2>
            <p className="mt-0.5 font-mono text-2xs text-slate">{vin}</p>
          </div>
          <Button ref={closeButton} variant="ghost" size="sm" onClick={onClose}>
            Close
          </Button>
        </div>

        <div className="flex gap-1 overflow-x-auto border-b border-slate/10 px-2 py-2">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setTab(item.id);
                setError(null);
              }}
              className={cx(
                'focus-ring shrink-0 rounded-md px-2.5 py-1.5 text-2xs font-medium transition',
                tab === item.id ? 'bg-mint text-navy' : 'text-slate hover:bg-paper',
              )}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {tab === 'csv' ? (
            <div className="space-y-2">
              <Field
                label="Charging sessions CSV"
                hint="Columns: session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c · max 2 MB"
              >
                <input
                  type="file"
                  accept=".csv,text/csv"
                  className="block w-full text-xs text-ink file:mr-3 file:rounded-md file:border file:border-slate/30 file:bg-white file:px-3 file:py-1.5 file:text-xs file:font-medium"
                  onChange={(event) => {
                    setFile(event.target.files?.[0] ?? null);
                    setError(null);
                  }}
                />
              </Field>
              {file ? <p className="text-2xs text-slate">Selected: {file.name}</p> : null}
            </div>
          ) : null}

          {tab === 'obd' ? (
            <div className="space-y-3">
              <Field label="SOCE / BMS SoH (%)" htmlFor="soce">
                <input
                  id="soce"
                  type="number"
                  min={0}
                  max={100}
                  step="0.1"
                  className={inputClass}
                  value={soce}
                  onChange={(event) => setSoce(event.target.value)}
                />
              </Field>
              <Field label="Cell group voltages (V, comma separated)" htmlFor="voltages">
                <textarea
                  id="voltages"
                  rows={3}
                  className="w-full rounded-md border border-slate/30 p-2 font-mono text-xs"
                  value={voltages}
                  onChange={(event) => setVoltages(event.target.value)}
                />
              </Field>
              <Field label="Pack temperature (°C)" htmlFor="pack-temp">
                <input
                  id="pack-temp"
                  type="number"
                  step="0.1"
                  className={inputClass}
                  value={packTemp}
                  onChange={(event) => setPackTemp(event.target.value)}
                />
              </Field>
            </div>
          ) : null}

          {tab === 'partner' ? (
            <div className="space-y-3">
              <Field
                label="Partner SoH score (%)"
                htmlFor="score"
                hint="Stored with the −2 point optimism bias correction."
              >
                <input
                  id="score"
                  type="number"
                  min={0}
                  max={100}
                  step="0.1"
                  className={inputClass}
                  value={score}
                  onChange={(event) => setScore(event.target.value)}
                />
              </Field>
              <Field label="Vendor" htmlFor="vendor">
                <input
                  id="vendor"
                  className={inputClass}
                  value={vendor}
                  onChange={(event) => setVendor(event.target.value)}
                />
              </Field>
            </div>
          ) : null}

          {tab === 'service' ? (
            <Field label="Service history JSON" htmlFor="service-json">
              <textarea
                id="service-json"
                rows={9}
                className="w-full rounded-md border border-slate/30 p-2 font-mono text-xs"
                value={serviceJson}
                onChange={(event) => setServiceJson(event.target.value)}
              />
            </Field>
          ) : null}

          {tab === 'recall' ? (
            <Field label="Recall JSON" htmlFor="recall-json">
              <textarea
                id="recall-json"
                rows={7}
                className="w-full rounded-md border border-slate/30 p-2 font-mono text-xs"
                value={recallJson}
                onChange={(event) => setRecallJson(event.target.value)}
              />
            </Field>
          ) : null}

          {error ? <ErrorNote>{error}</ErrorNote> : null}
          <p className="text-2xs leading-relaxed text-slate">
            Uploading stores the evidence and re-runs the appraisal, so the SoH, offer and route on
            the page update immediately.
          </p>
        </div>

        <div className="flex items-center justify-between border-t border-slate/15 px-4 py-3">
          <span className="text-2xs text-slate">{busy ? <Spinner label="Working" /> : null}</span>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => void submit()} disabled={busy}>
              {busy ? 'Uploading…' : 'Upload & re-appraise'}
            </Button>
          </div>
        </div>
      </aside>
    </div>
  );
}

const usd0Formatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 0,
});

const usd2Formatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function usd(value: number, digits: 0 | 2 = 0): string {
  return digits === 2 ? usd2Formatter.format(value) : usd0Formatter.format(value);
}

/** Money with an explicit sign, used for deltas: +$637 / −$2,410. */
export function signedUsd(value: number, digits: 0 | 2 = 0): string {
  const sign = value > 0 ? '+' : value < 0 ? '−' : '';
  return `${sign}${usd(Math.abs(value), digits)}`;
}

export function num(value: number, digits = 1): string {
  return value.toFixed(digits);
}

export function pct(value: number, digits = 1): string {
  return `${value.toFixed(digits)}%`;
}

export function share(weight: number): string {
  return `${Math.round(weight * 100)}%`;
}

export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function relativeTime(iso: string): string {
  const diffMs = Date.now() - new Date(iso).getTime();
  const minutes = Math.round(diffMs / 60_000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? 'yesterday' : `${days} days ago`;
}

/** "Tesla Model 3 2023" from the model row, falling back to the VIN. */
export function vehicleLabel(
  vehicle: { modelYear: number; evModel?: { make: string; model: string } } | undefined,
  vin: string,
): string {
  if (!vehicle?.evModel) {
    return vin;
  }
  return `${vehicle.evModel.make} ${vehicle.evModel.model} ${vehicle.modelYear}`;
}

export function miles(value: number): string {
  return `${new Intl.NumberFormat('en-US').format(value)} mi`;
}

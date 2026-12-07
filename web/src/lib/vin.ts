/**
 * North-American VIN check-digit validation (17 characters, position 9).
 *
 * The gateway re-validates the VIN, so this is a typing aid: it catches a mistyped VIN before an
 * appraisal round-trip. Model years with no check digit authority (some imports) still pass the
 * structural checks.
 */

const TRANSLITERATION: Record<string, number> = {
  A: 1,
  B: 2,
  C: 3,
  D: 4,
  E: 5,
  F: 6,
  G: 7,
  H: 8,
  J: 1,
  K: 2,
  L: 3,
  M: 4,
  N: 5,
  P: 7,
  R: 9,
  S: 2,
  T: 3,
  U: 4,
  V: 5,
  W: 6,
  X: 7,
  Y: 8,
  Z: 9,
  '0': 0,
  '1': 1,
  '2': 2,
  '3': 3,
  '4': 4,
  '5': 5,
  '6': 6,
  '7': 7,
  '8': 8,
  '9': 9,
};

const WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2];

export type VinCheck = { ok: true; vin: string } | { ok: false; error: string };

export function validateVin(raw: string): VinCheck {
  const vin = raw.trim().toUpperCase();
  if (vin.length === 0) {
    return { ok: false, error: 'Enter a VIN to start.' };
  }
  if (vin.length !== 17) {
    return { ok: false, error: `A VIN has 17 characters; this one has ${vin.length}.` };
  }
  if (/[^A-HJ-NPR-Z0-9]/.test(vin)) {
    return { ok: false, error: 'A VIN never contains I, O or Q.' };
  }

  let sum = 0;
  for (let index = 0; index < vin.length; index += 1) {
    const character = vin[index] ?? '';
    const weight = WEIGHTS[index] ?? 0;
    sum += (TRANSLITERATION[character] ?? 0) * weight;
  }
  const remainder = sum % 11;
  const expected = remainder === 10 ? 'X' : String(remainder);
  const actual = vin[8];

  if (actual !== expected) {
    return {
      ok: false,
      error: `Check digit mismatch: position 9 should be “${expected}”, not “${actual}”.`,
    };
  }
  return { ok: true, vin };
}

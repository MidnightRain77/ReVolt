import { validateVin } from '../vin';

describe('validateVin', () => {
  it('accepts the demo VINs', () => {
    for (const vin of [
      '5YJ3EA1S8PF900001',
      'KM8KR8A1XNU900002',
      '3FMK1R5A0NM900003',
      'WVGF1E1A6MD900004',
    ]) {
      expect(validateVin(vin)).toEqual({ ok: true, vin });
    }
  });

  it('rejects a wrong check digit', () => {
    const result = validateVin('5YJ3EA1S9PF900001');
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error).toMatch(/Check digit mismatch/);
    }
  });

  it('rejects illegal characters and wrong lengths', () => {
    expect(validateVin('5YJ3EA1S8PF90000O').ok).toBe(false);
    expect(validateVin('123').ok).toBe(false);
  });
});

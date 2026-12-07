/**
 * Plain-language explanations for the fusion flags (CLAUDE.md §7.5). Shown as tooltips so an
 * appraiser can read the reason without a spec.
 */
export const FLAG_INFO: Record<string, { label: string; description: string }> = {
  CONFLICT: {
    label: 'Sources disagree',
    description: 'Sources disagree; showing the most trusted source.',
  },
  LOW_EVIDENCE: {
    label: 'Low evidence',
    description:
      'Only basic data so far — the range is wide. Ask for charging history or an OBD read.',
  },
  CELL_IMBALANCE: {
    label: 'Cell imbalance',
    description: 'One cell group is weaker than the rest; the pack may be a second-life candidate.',
  },
  PACK_REPLACED: {
    label: 'Pack replaced',
    description: 'The pack was replaced; ageing is measured from the replacement date.',
  },
  RECALL_OPEN: {
    label: 'Open recall',
    description: 'An open battery recall applies to this model year. Resolve it before certifying.',
  },
  COLD_READINGS: {
    label: 'Cold readings',
    description:
      'Cold-weather readings were kept because too few warm sessions exist; they read low.',
  },
};

export function flagInfo(flag: string): { label: string; description: string } {
  return FLAG_INFO[flag] ?? { label: flag, description: flag };
}

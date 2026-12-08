import { z } from 'zod';

/**
 * Runtime contracts for the gateway responses the UI reads.
 *
 * `src/api/schema.d.ts` is generated from the gateway's OpenAPI document (`npm run gen:api`);
 * these schemas add the numeric guarantees the screens rely on, because the generated types
 * describe Jackson's JsonNode fields only as opaque nodes.
 */

export const ROUTES = ['CPO', 'RETAIL', 'WHOLESALE', 'SECOND_LIFE'] as const;
export type Route = (typeof ROUTES)[number];

export const FLAGS = [
  'CONFLICT',
  'LOW_EVIDENCE',
  'CELL_IMBALANCE',
  'PACK_REPLACED',
  'RECALL_OPEN',
  'COLD_READINGS',
] as const;
export type Flag = (typeof FLAGS)[number];

export const TIERS = ['A', 'B', 'C', 'D'] as const;
export type Tier = (typeof TIERS)[number];

const num = z.number();

export const contributionSchema = z.object({
  name: z.string(),
  tier: z.enum(TIERS),
  soh: num,
  sigma: num,
  weight: num.optional(),
  precision: num.optional(),
});
export type Contribution = z.infer<typeof contributionSchema>;

export const shapFeatureSchema = z.object({
  feature: z.string(),
  value: num,
  contribution: num,
});
export type ShapFeature = z.infer<typeof shapFeatureSchema>;

export const forecastPointSchema = z.object({
  t_years: num,
  mean: num,
  sigma: num,
});
export const forecastSchema = z.object({
  points: z.array(forecastPointSchema),
  t_end_years: num.optional(),
  p_below_floor: num.optional(),
});
export type Forecast = z.infer<typeof forecastSchema>;

export const offerSchema = z.object({
  v_book_usd: num,
  battery_adj_usd: num,
  reserve_usd: num,
  offer_usd: num,
  lcb: num.optional(),
  soh_ref: num.optional(),
  coverage: num.optional(),
  p_below_floor: num.optional(),
  k_usd_per_soh_pt: num.optional(),
});
export type Offer = z.infer<typeof offerSchema>;

export const ladderStepSchema = z.object({
  name: z.string(),
  label: z.string(),
  available: z.boolean(),
  bonus_usd: num.optional(),
  offer: offerSchema.optional(),
});
export const ladderSchema = z.object({
  steps: z.array(ladderStepSchema).default([]),
  evidence_bonus_usd: num.optional(),
});
export type Ladder = z.infer<typeof ladderSchema>;

export const warrantySchema = z.object({
  as_of: z.string().optional(),
  years: num,
  ends_on: z.string(),
  soh_floor_pct: num,
  miles_remaining: num,
  years_remaining: num,
});
export type Warranty = z.infer<typeof warrantySchema>;

export const appraisalAlertSchema = z.object({
  kind: z.string(),
  value: num,
  message: z.string(),
});
export type AppraisalAlert = z.infer<typeof appraisalAlertSchema>;

export const appraisalPayloadSchema = z
  .object({
    fusion: z
      .object({ tiers_present: z.array(z.string()).default([]) })
      .passthrough()
      .optional(),
    shap_top: z.array(shapFeatureSchema).default([]),
    warranty: warrantySchema.optional(),
    alerts: z.array(appraisalAlertSchema).default([]),
  })
  .passthrough();

export const appraisalSchema = z.object({
  id: z.string(),
  vin: z.string(),
  synthetic: z.boolean(),
  createdAt: z.string(),
  createdBy: z.string(),
  modelVersion: z.string().optional(),
  configHash: z.string().optional(),
  evidenceIds: z.array(z.string()).default([]),
  sohMean: num,
  sohSigma: num,
  ciLow: num,
  ciHigh: num,
  lcb: num,
  flags: z.array(z.string()).default([]),
  route: z.string().nullable().optional(),
  reasons: z.array(z.string()).default([]),
  contributions: z.array(contributionSchema).default([]),
  forecast: forecastSchema.optional(),
  offer: offerSchema.optional(),
  ladder: ladderSchema.optional(),
  alerts: z.array(appraisalAlertSchema).default([]),
  payload: appraisalPayloadSchema,
});
export type Appraisal = z.infer<typeof appraisalSchema>;

export const explainSchema = z.object({
  appraisalId: z.string(),
  text: z.string(),
  provider: z.string(),
  model: z.string(),
  audience: z.string(),
  guardrailTriggered: z.boolean(),
  cached: z.boolean(),
  promptVersion: z.string().optional().default(''),
});
export type Explain = z.infer<typeof explainSchema>;

export const recentAppraisalSchema = z.object({
  id: z.string(),
  vin: z.string(),
  synthetic: z.boolean(),
  createdAt: z.string(),
  route: z.string().nullable().optional(),
  sohMean: num,
  sohSigma: num,
  ciLow: num,
  ciHigh: num,
  lcb: num,
  flags: z.array(z.string()).default([]),
});
export type RecentAppraisal = z.infer<typeof recentAppraisalSchema>;

export const evModelSchema = z.object({
  id: z.string(),
  make: z.string(),
  model: z.string(),
  yearFrom: num.optional(),
  yearTo: num.optional(),
  usableKwh: num,
  chemistry: z.string(),
  warrantyYears: num.optional(),
  warrantyMiles: num.optional(),
  warrantySohFloorPct: num.optional(),
  msrpUsd: num.optional(),
  packReplacementCostUsd: num.optional(),
  source: z.string().optional(),
});

export const vehicleSchema = z.object({
  id: z.string(),
  vin: z.string(),
  modelYear: num,
  odometerMiles: num,
  climateZone: z.string(),
  inServiceDate: z.string().optional(),
  packReplacedOn: z.string().nullable().optional(),
  synthetic: z.boolean(),
  evModel: evModelSchema.optional(),
});
export type Vehicle = z.infer<typeof vehicleSchema>;

export const alertSchema = z.object({
  id: z.string(),
  vin: z.string(),
  type: z.string(),
  status: z.string(),
  createdAt: z.string(),
  payload: z
    .object({ message: z.string().optional(), value: num.optional() })
    .passthrough()
    .optional(),
});
export type Alert = z.infer<typeof alertSchema>;

export const tokenResponseSchema = z.object({
  accessToken: z.string(),
  refreshToken: z.string(),
  tokenType: z.string(),
  expiresInSeconds: num,
  user: z.object({ id: z.string(), email: z.string(), role: z.string() }),
});
export type TokenResponse = z.infer<typeof tokenResponseSchema>;
export type UserSummary = TokenResponse['user'];

export const certificateSchema = z.object({
  id: z.string(),
  appraisalId: z.string(),
  vin: z.string(),
  issuedAt: z.string(),
  signature: z.string(),
  payload: z.record(z.unknown()),
  qrContent: z.string(),
});
export type Certificate = z.infer<typeof certificateSchema>;

export const customerLinkSchema = z.object({
  token: z.string(),
  url: z.string(),
  expiresAt: z.string(),
});
export type CustomerLink = z.infer<typeof customerLinkSchema>;

export const evidenceResponseSchema = z.object({
  id: z.string(),
  tier: z.string().optional(),
  type: z.string().optional(),
  rowCount: num.nullable().optional(),
});
export type EvidenceResponse = z.infer<typeof evidenceResponseSchema>;

export const eventEnvelopeSchema = z.object({
  event_id: z.string(),
  type: z.string(),
  vin: z.string(),
  occurred_at: z.string(),
  source: z.string(),
  schema_version: num,
  payload: z.record(z.unknown()).default({}),
});
export type FeedEvent = z.infer<typeof eventEnvelopeSchema>;

export const serviceVisitSchema = z.object({
  evidence: evidenceResponseSchema,
  simulated: z.boolean(),
  socePct: num,
  eventId: z.string().nullable().optional(),
});
export type ServiceVisit = z.infer<typeof serviceVisitSchema>;

export const publicOfferSchema = z.object({
  vin: z.string(),
  model: z.string().optional(),
  expiresAt: z.string(),
  synthetic: z.boolean(),
  sohMean: num,
  sohSigma: num,
  ciLow: num,
  ciHigh: num,
  lcb: num,
  vBookUsd: num,
  batteryAdjUsd: num,
  reserveUsd: num,
  offerUsd: num,
  route: z.string().nullable().optional(),
  reasons: z.array(z.string()).default([]),
  nextEvidence: z.string().nullable().optional(),
  nextAchievableBonusUsd: num.nullable().optional(),
  ladder: ladderSchema.optional(),
});
export type PublicOffer = z.infer<typeof publicOfferSchema>;

export const customerEvidenceSchema = z.object({
  evidenceId: z.string(),
  rowCount: num.nullable().optional(),
  previousOfferUsd: num,
  offerUsd: num,
  evidenceBonusUsd: num,
  appraisal: appraisalSchema,
});
export type CustomerEvidence = z.infer<typeof customerEvidenceSchema>;

export const verifySchema = z.object({
  status: z.enum(['VALID', 'TAMPERED', 'REVOKED']),
  id: z.string(),
  issuedAt: z.string(),
  signature: z.string(),
  payload: z.record(z.unknown()),
  qrContent: z.string(),
});
export type VerifyResult = z.infer<typeof verifySchema>;

export const portfolioSchema = z.object({
  vehicles: num,
  syntheticVehicles: num,
  averageSohMean: num,
  averageCiLow: num,
  averageCiHigh: num,
  routeCounts: z.record(num),
  openAlerts: num,
  kwhFirstLife: num,
  kwhSecondLife: num,
  topRisks: z.array(z.record(z.unknown())).default([]),
});
export type Portfolio = z.infer<typeof portfolioSchema>;

/** One rung of the held-out SoH ablation (CLAUDE.md §14). */
export const evalLevelSchema = z.object({
  level: num,
  label: z.string(),
  n: num,
  mae: num,
  rmse: num,
  coverage: num,
  mean_ci_half_width: num,
});
export type EvalLevel = z.infer<typeof evalLevelSchema>;

/**
 * `GET /api/dashboard/eval-summary` — `eval/summary.json` as written by `make eval`.
 *
 * Only the fields the Impact panel reads are required; the document carries a great deal more
 * (route confusion, assumptions, deck comparison) and the panel must not invent any of it.
 */
export const evalSummarySchema = z.object({
  synthetic: z.boolean(),
  caption: z.string(),
  dataset: z.object({
    held_out_vehicles: num,
    model_version: z.string(),
    k_usd_per_soh_pt: num,
  }),
  ablation: z.array(evalLevelSchema),
  offers: z.object({
    revolt: z.object({ mae: num }),
    battery_blind: z.object({ mae: num }),
  }),
  impact: z.object({
    assumptions: z.object({ trade_ins_per_year: num, cpo_premium_usd: num }),
    per_dealership_year: z.object({
      losses_avoided_usd: num,
      certified_premium_usd: num,
      total_benefit_usd: num,
      kwh_first_life: num,
      kwh_second_life: num,
      co2_avoided_tonnes: num,
    }),
    roi: z.object({ annual_cost_usd: num, multiple: num.nullable() }),
  }),
});
export type EvalSummary = z.infer<typeof evalSummarySchema>;

export const inventoryRowSchema = z.object({
  vin: z.string(),
  model: z.string(),
  synthetic: z.boolean(),
  sohMean: num,
  ciLow: num,
  ciHigh: num,
  route: z.string(),
  flags: z.array(z.string()).default([]),
  openAlerts: num,
  createdAt: z.string(),
});
export type InventoryRow = z.infer<typeof inventoryRowSchema>;

/** One agent tool invocation from the audit trail (Orchestration → Agent calls). */
export const agentCallSchema = z.object({
  id: z.string(),
  actor: z.string(),
  at: z.string(),
  details: z
    .object({
      tool: z.string().optional(),
      vin: z.string().optional(),
      route: z.string().optional(),
      count: num.optional(),
      soh_mean: num.optional(),
      offer_usd: num.optional(),
    })
    .passthrough(),
});
export type AgentCall = z.infer<typeof agentCallSchema>;

export const timelineReadingSchema = z.object({
  tYears: num,
  soh: num,
  observedOn: z.string(),
  source: z.string(),
});
export type TimelineReading = z.infer<typeof timelineReadingSchema>;

export const timelineSchema = z.object({
  vin: z.string(),
  tYears: num,
  soh: num,
  rate: num,
  cov: z.unknown().optional(),
  updatedAt: z.string(),
  forecast: forecastSchema.optional(),
  warranty: warrantySchema.optional(),
  readings: z.array(timelineReadingSchema).default([]),
});
export type Timeline = z.infer<typeof timelineSchema>;

/** Problem+json error body (CLAUDE.md §13). */
export const problemSchema = z
  .object({
    title: z.string().optional(),
    status: z.number().optional(),
    detail: z.string().optional(),
    code: z.string().optional(),
    errors: z
      .array(z.object({ field: z.string().nullable().optional(), message: z.string() }))
      .optional(),
  })
  .passthrough();

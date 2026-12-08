import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, apiJson, jsonBody } from './client';
import {
  eventEnvelopeSchema,
  serviceVisitSchema,
  type FeedEvent,
  type ServiceVisit,
} from './types';
import {
  agentCallSchema,
  alertSchema,
  appraisalSchema,
  certificateSchema,
  customerEvidenceSchema,
  customerLinkSchema,
  evalSummarySchema,
  evidenceResponseSchema,
  explainSchema,
  inventoryRowSchema,
  portfolioSchema,
  publicOfferSchema,
  recentAppraisalSchema,
  timelineSchema,
  vehicleSchema,
  verifySchema,
  type Alert,
  type Appraisal,
  type Certificate,
  type CustomerLink,
  type EvidenceResponse,
  type Explain,
  type InventoryRow,
  type Portfolio,
  type PublicOffer,
  type RecentAppraisal,
  type Timeline,
  type Vehicle,
  type VerifyResult,
  type CustomerEvidence,
  type AgentCall,
  type EvalSummary,
} from './types';
import { z } from 'zod';

export const queryKeys = {
  recentAppraisals: (limit: number) => ['appraisals', 'recent', limit] as const,
  appraisal: (vin: string) => ['appraisal', vin] as const,
  vehicle: (vin: string) => ['vehicle', vin] as const,
  vehicles: ['vehicles'] as const,
  alerts: ['alerts'] as const,
  timeline: (vin: string) => ['timeline', vin] as const,
  recentEvents: ['events', 'recent'] as const,
  publicOffer: (token: string) => ['public-offer', token] as const,
  verify: (id: string) => ['verify', id] as const,
  portfolio: ['dashboard', 'portfolio'] as const,
  inventory: ['dashboard', 'inventory'] as const,
  evalSummary: ['dashboard', 'eval-summary'] as const,
  agentCalls: (limit: number) => ['audit', 'agent-calls', limit] as const,
};

/** Recent tool invocations by an orchestrator agent, read from the audit log. */
export function useAgentCalls(limit = 10) {
  return useQuery({
    queryKey: queryKeys.agentCalls(limit),
    queryFn: () =>
      apiJson<AgentCall[]>(`/api/audit/agent-calls?limit=${limit}`, z.array(agentCallSchema)),
  });
}

export function useRecentAppraisals(limit = 20) {
  return useQuery({
    queryKey: queryKeys.recentAppraisals(limit),
    queryFn: () =>
      apiJson<RecentAppraisal[]>(
        `/api/appraisals/recent?limit=${limit}`,
        z.array(recentAppraisalSchema),
      ),
  });
}

export function useVehicles() {
  return useQuery({
    queryKey: queryKeys.vehicles,
    queryFn: () => apiJson<Vehicle[]>('/api/vehicles', z.array(vehicleSchema)),
    staleTime: 60_000,
  });
}

export function useTimeline(vin: string) {
  return useQuery({
    queryKey: queryKeys.timeline(vin),
    enabled: Boolean(vin),
    queryFn: () =>
      apiJson<Timeline>(`/api/vehicles/${encodeURIComponent(vin)}/timeline`, timelineSchema),
  });
}

export function usePublicOffer(token: string) {
  return useQuery({
    queryKey: queryKeys.publicOffer(token),
    enabled: Boolean(token),
    retry: false,
    queryFn: () =>
      apiJson<PublicOffer>(`/api/public/offer/${encodeURIComponent(token)}`, publicOfferSchema),
  });
}

export function useUploadCustomerEvidence(token: string) {
  const client = useQueryClient();
  return useMutation<CustomerEvidence, Error, File>({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append('file', file);
      return apiJson<CustomerEvidence>(
        `/api/public/offer/${encodeURIComponent(token)}/evidence`,
        customerEvidenceSchema,
        { method: 'POST', body: form },
      );
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: queryKeys.publicOffer(token) });
    },
  });
}

export function useVerifyCertificate(id: string) {
  return useQuery({
    queryKey: queryKeys.verify(id),
    enabled: Boolean(id),
    retry: false,
    queryFn: () =>
      apiJson<VerifyResult>(
        `/api/public/certificates/${encodeURIComponent(id)}/verify`,
        verifySchema,
      ),
  });
}

export function usePortfolio() {
  return useQuery({
    queryKey: queryKeys.portfolio,
    queryFn: () => apiJson<Portfolio>('/api/dashboard/portfolio', portfolioSchema),
  });
}

/** The held-out evaluation behind the Impact panel (`make eval` → `eval/summary.json`). */
export function useEvalSummary() {
  return useQuery({
    queryKey: queryKeys.evalSummary,
    queryFn: () => apiJson<EvalSummary>('/api/dashboard/eval-summary', evalSummarySchema),
    staleTime: 5 * 60_000,
  });
}

export function useInventory() {
  return useQuery({
    queryKey: queryKeys.inventory,
    queryFn: () =>
      apiJson<InventoryRow[]>('/api/dashboard/inventory?limit=500', z.array(inventoryRowSchema)),
  });
}

export function useRecentEvents() {
  return useQuery({
    queryKey: queryKeys.recentEvents,
    queryFn: () => apiJson<FeedEvent[]>('/api/events/recent', z.array(eventEnvelopeSchema)),
    staleTime: 0,
  });
}

/** DEMO_MODE service visit: an empty body asks the ml-service for the next reading. */
export function useSimulateServiceVisit(vin: string) {
  const client = useQueryClient();
  return useMutation<ServiceVisit, Error, void>({
    mutationFn: () =>
      apiJson<ServiceVisit>(
        `/api/vehicles/${encodeURIComponent(vin)}/service-visits`,
        serviceVisitSchema,
        jsonBody({}),
      ),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: queryKeys.timeline(vin) });
      void client.invalidateQueries({ queryKey: queryKeys.appraisal(vin) });
      void client.invalidateQueries({ queryKey: queryKeys.alerts });
      void client.invalidateQueries({ queryKey: queryKeys.recentAppraisals(20) });
    },
  });
}

export function useAlerts() {
  return useQuery({
    queryKey: queryKeys.alerts,
    queryFn: () => apiJson<Alert[]>('/api/alerts', z.array(alertSchema)),
  });
}

export function useVehicle(vin: string | undefined) {
  return useQuery({
    queryKey: queryKeys.vehicle(vin ?? ''),
    enabled: Boolean(vin),
    queryFn: () =>
      apiJson<Vehicle>(`/api/vehicles/${encodeURIComponent(vin ?? '')}`, vehicleSchema),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
}

/**
 * The latest appraisal, or null when this car has never been appraised. A 404 is a normal state
 * on the hero screen (the operator has just typed a VIN), not an error to retry.
 */
export function useAppraisal(vin: string | undefined) {
  return useQuery({
    queryKey: queryKeys.appraisal(vin ?? ''),
    enabled: Boolean(vin),
    queryFn: async (): Promise<Appraisal | null> => {
      try {
        return await apiJson<Appraisal>(
          `/api/vehicles/${encodeURIComponent(vin ?? '')}/appraisals/latest`,
          appraisalSchema,
        );
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          return null;
        }
        throw error;
      }
    },
  });
}

export function useAppraise(vin: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiJson<Appraisal>(`/api/vehicles/${encodeURIComponent(vin)}/appraisals`, appraisalSchema, {
        method: 'POST',
      }),
    onSuccess: (appraisal) => {
      client.setQueryData(queryKeys.appraisal(vin), appraisal);
      void client.invalidateQueries({ queryKey: queryKeys.recentAppraisals(20) });
      void client.invalidateQueries({ queryKey: queryKeys.alerts });
    },
  });
}

export function useUploadJsonEvidence(vin: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { type: string; payload: unknown; sourceLabel?: string }) =>
      apiJson<EvidenceResponse>(
        `/api/vehicles/${encodeURIComponent(vin)}/evidence`,
        evidenceResponseSchema,
        jsonBody({
          type: body.type,
          payload: body.payload,
          sourceLabel: body.sourceLabel ?? 'appraiser upload',
        }),
      ),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: queryKeys.appraisal(vin) });
    },
  });
}

export function useUploadCsvEvidence(vin: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append('file', file);
      form.append('source_label', 'appraiser upload');
      return apiJson<EvidenceResponse>(
        `/api/vehicles/${encodeURIComponent(vin)}/evidence`,
        evidenceResponseSchema,
        { method: 'POST', body: form },
      );
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: queryKeys.appraisal(vin) });
    },
  });
}

/**
 * Explain a stored appraisal. The gateway stores the text and audits whether the numeric
 * guardrail rejected a model answer, so the response carries that flag for the UI to show.
 */
export function useExplain(appraisalId: string | undefined, audience: 'appraiser' | 'customer') {
  return useMutation<Explain, Error, void>({
    mutationFn: () => {
      if (!appraisalId) {
        throw new Error('Save an appraisal before asking for an explanation');
      }
      return apiJson<Explain>(
        `/api/appraisals/${appraisalId}/explain?audience=${audience}`,
        explainSchema,
        { method: 'POST' },
      );
    },
  });
}

/** Customer-safe explanation behind the offer link (no auth). */
export function useCustomerExplain(token: string) {
  return useMutation<Explain, Error, void>({
    mutationFn: () =>
      apiJson<Explain>(`/api/public/offer/${encodeURIComponent(token)}/explain`, explainSchema, {
        method: 'POST',
      }),
  });
}

export function useCertificate(appraisalId: string | undefined) {
  return useMutation<Certificate, Error, void>({
    mutationFn: () => {
      if (!appraisalId) {
        throw new Error('Save an appraisal before issuing a certificate');
      }
      return apiJson<Certificate>(`/api/appraisals/${appraisalId}/certificate`, certificateSchema, {
        method: 'POST',
      });
    },
  });
}

export function useCustomerLink(appraisalId: string | undefined) {
  return useMutation<CustomerLink, Error, void>({
    mutationFn: () => {
      if (!appraisalId) {
        throw new Error('Save an appraisal before creating a customer link');
      }
      return apiJson<CustomerLink>(
        `/api/appraisals/${appraisalId}/customer-link`,
        customerLinkSchema,
        { method: 'POST' },
      );
    },
  });
}

export type { Appraisal, Certificate, CustomerLink, EvidenceResponse, Vehicle };

package com.revolt.gateway.certificate;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.revolt.gateway.appraisal.Appraisal;
import com.revolt.gateway.appraisal.AppraisalRepository;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.common.CanonicalJson;
import com.revolt.gateway.common.Hashes;
import com.revolt.gateway.common.NotFoundException;
import com.revolt.gateway.config.CertificateProperties;
import com.revolt.gateway.config.PublicProperties;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Battery Health Certificates (CLAUDE.md §10, §13).
 *
 * <p>The certificate is a canonical JSON payload signed with HMAC-SHA256. The payload carries only
 * what the certificate claims — the vehicle, the SoH with its 90% CI, the LCB, the route and the
 * model version — and {@link CanonicalJson} sorts keys and fixes numeric precision, so PostgreSQL's
 * JSONB reordering cannot break a valid signature while any changed value will.
 *
 * <p>Issuing is idempotent: one certificate per appraisal (the schema's unique constraint), so a
 * second request returns the certificate that was already signed.
 */
@Service
public class CertificateService {

  private final CertificateRepository certificates;
  private final AppraisalRepository appraisals;
  private final CertificateProperties properties;
  private final PublicProperties publicProperties;
  private final AuditService auditService;
  private final ObjectMapper objectMapper;

  public CertificateService(
      CertificateRepository certificates,
      AppraisalRepository appraisals,
      CertificateProperties properties,
      PublicProperties publicProperties,
      AuditService auditService,
      ObjectMapper objectMapper) {
    this.certificates = certificates;
    this.appraisals = appraisals;
    this.properties = properties;
    this.publicProperties = publicProperties;
    this.auditService = auditService;
    this.objectMapper = objectMapper;
  }

  @Transactional
  public CertificateResponse issue(UUID appraisalId, String actor) {
    Certificate existing = certificates.findByAppraisalId(appraisalId).orElse(null);
    if (existing != null) {
      return response(existing);
    }
    Appraisal appraisal =
        appraisals
            .findById(appraisalId)
            .orElseThrow(() -> new NotFoundException("No appraisal with id " + appraisalId));

    Certificate certificate = new Certificate();
    certificate.setId(UUID.randomUUID());
    certificate.setVehicle(appraisal.getVehicle());
    certificate.setAppraisal(appraisal);
    certificate.setIssuedAt(Instant.now().truncatedTo(ChronoUnit.SECONDS));
    certificate.setRevoked(false);

    JsonNode payload = payload(certificate, appraisal);
    certificate.setPayload(payload);
    certificate.setSignature(
        Hashes.hmacSha256Hex(properties.hmacSecret(), CanonicalJson.of(payload)));
    certificates.save(certificate);

    auditService.record(
        actor,
        AuditAction.CERTIFICATE_ISSUE,
        "CERTIFICATE",
        certificate.getId().toString(),
        Map.of(
            "vin", appraisal.getVehicle().getVin(),
            "appraisalId", appraisal.getId().toString()));
    return response(certificate);
  }

  @Transactional(readOnly = true)
  public VerifyResponse verify(UUID id) {
    Certificate certificate =
        certificates
            .findById(id)
            .orElseThrow(() -> new NotFoundException("No certificate with id " + id));
    String expected =
        Hashes.hmacSha256Hex(properties.hmacSecret(), CanonicalJson.of(certificate.getPayload()));
    String status;
    if (certificate.isRevoked()) {
      status = "REVOKED";
    } else if (Hashes.constantTimeEquals(expected, certificate.getSignature())) {
      status = "VALID";
    } else {
      status = "TAMPERED";
    }
    return new VerifyResponse(
        status,
        certificate.getId(),
        certificate.getIssuedAt(),
        certificate.getSignature(),
        certificate.getPayload(),
        qrContent(certificate.getId()));
  }

  public String qrContent(UUID certificateId) {
    return publicProperties.publicBaseUrl() + "/verify/" + certificateId;
  }

  private JsonNode payload(Certificate certificate, Appraisal appraisal) {
    ObjectNode payload = objectMapper.createObjectNode();
    payload.put("certificate_id", certificate.getId().toString());
    payload.put("vin", appraisal.getVehicle().getVin());
    payload.put("model", modelLabel(appraisal));
    payload.put("soh_mean", appraisal.getSohMean().doubleValue());
    payload.put("ci90_low", appraisal.getCiLow().doubleValue());
    payload.put("ci90_high", appraisal.getCiHigh().doubleValue());
    payload.put("lcb", appraisal.getCiLow().doubleValue());
    payload.put("route", appraisal.getRoute() == null ? null : appraisal.getRoute().name());
    payload.put("issued_at", certificate.getIssuedAt().toString());
    payload.put("model_version", appraisal.getModelVersion());
    return payload;
  }

  private static String modelLabel(Appraisal appraisal) {
    var model = appraisal.getVehicle().getEvModel();
    if (model == null) {
      return "Unknown";
    }
    return model.getMake() + " " + model.getModel() + " " + appraisal.getVehicle().getModelYear();
  }

  private CertificateResponse response(Certificate certificate) {
    return new CertificateResponse(
        certificate.getId(),
        certificate.getAppraisal().getId(),
        certificate.getVehicle().getVin(),
        certificate.getIssuedAt(),
        certificate.getSignature(),
        certificate.getPayload(),
        qrContent(certificate.getId()));
  }

  /** A signed certificate as returned to the appraiser (MANAGER+). */
  public record CertificateResponse(
      UUID id,
      UUID appraisalId,
      String vin,
      Instant issuedAt,
      String signature,
      JsonNode payload,
      String qrContent) {}

  /**
   * The public verification answer; {@code payload} is the stored claim so a human can compare.
   *
   * <p>{@code signature} is public proof material (it is what the verify page fingerprints), not a
   * secret: the HMAC key that produced it never leaves the gateway.
   */
  public record VerifyResponse(
      String status,
      UUID id,
      Instant issuedAt,
      String signature,
      JsonNode payload,
      String qrContent) {}
}

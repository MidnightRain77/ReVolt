package com.revolt.gateway.certificate;

import com.revolt.gateway.appraisal.Appraisal;
import com.revolt.gateway.appraisal.AppraisalRepository;
import com.revolt.gateway.audit.AuditAction;
import com.revolt.gateway.audit.AuditService;
import com.revolt.gateway.common.ApiException;
import com.revolt.gateway.common.Hashes;
import com.revolt.gateway.common.NotFoundException;
import com.revolt.gateway.config.CustomerLinkProperties;
import com.revolt.gateway.config.PublicProperties;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Public customer offer links (CLAUDE.md §10, §13).
 *
 * <p>The token is 32 random bytes, URL-safe, and shown once: only its SHA-256 hash is stored, so a
 * database leak cannot hand out working links. Links expire after {@code revolt.customer-link.ttl}
 * (seven days) and an expired token is answered with 410, never silently re-issued.
 */
@Service
public class CustomerLinkService {

  private final CustomerLinkRepository links;
  private final AppraisalRepository appraisals;
  private final CustomerLinkProperties properties;
  private final PublicProperties publicProperties;
  private final AuditService auditService;

  public CustomerLinkService(
      CustomerLinkRepository links,
      AppraisalRepository appraisals,
      CustomerLinkProperties properties,
      PublicProperties publicProperties,
      AuditService auditService) {
    this.links = links;
    this.appraisals = appraisals;
    this.properties = properties;
    this.publicProperties = publicProperties;
    this.auditService = auditService;
  }

  @Transactional
  public CustomerLinkResponse create(UUID appraisalId, String actor) {
    Appraisal appraisal =
        appraisals
            .findById(appraisalId)
            .orElseThrow(() -> new NotFoundException("No appraisal with id " + appraisalId));
    String token = Hashes.randomToken();
    CustomerLink link = new CustomerLink();
    link.setTokenHash(Hashes.sha256Hex(token));
    link.setAppraisal(appraisal);
    link.setExpiresAt(Instant.now().plus(properties.ttl()));
    links.save(link);

    auditService.record(
        actor,
        AuditAction.CUSTOMER_LINK_CREATE,
        "APPRAISAL",
        appraisalId.toString(),
        Map.of(
            "vin", appraisal.getVehicle().getVin(), "expiresAt", link.getExpiresAt().toString()));

    return new CustomerLinkResponse(
        token, publicProperties.publicBaseUrl() + "/offer/" + token, link.getExpiresAt());
  }

  /** Loads the link behind a raw token; 404 for an unknown token, 410 once it has expired. */
  @Transactional(readOnly = true)
  public ActiveLink requireActive(String token) {
    CustomerLink link =
        links
            .findByTokenHash(Hashes.sha256Hex(token))
            .orElseThrow(() -> new NotFoundException("No offer for this link"));
    if (!link.getExpiresAt().isAfter(Instant.now())) {
      throw new ApiException(
          HttpStatus.GONE, "LINK_EXPIRED", "This offer link has expired; ask for a new one");
    }
    Appraisal appraisal = link.getAppraisal();
    return new ActiveLink(
        appraisal.getId(),
        appraisal.getVehicle().getVin(),
        appraisal.getPayload().path("offer").path("offer_usd").asDouble(0),
        link.getExpiresAt());
  }

  /** The token plus where to send the customer; the token is never stored in clear. */
  public record CustomerLinkResponse(String token, String url, Instant expiresAt) {}

  /** Everything a public page needs, read inside the transaction so no lazy proxy escapes. */
  public record ActiveLink(UUID appraisalId, String vin, double offerUsd, Instant expiresAt) {}
}

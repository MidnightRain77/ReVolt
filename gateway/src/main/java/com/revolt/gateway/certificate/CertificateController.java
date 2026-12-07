package com.revolt.gateway.certificate;

import com.revolt.gateway.certificate.CertificateService.CertificateResponse;
import com.revolt.gateway.certificate.CertificateService.VerifyResponse;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.UUID;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Certificate issue (MANAGER+) and public verification (CLAUDE.md §10). */
@RestController
@RequestMapping(path = "/api", produces = MediaType.APPLICATION_JSON_VALUE)
@Tag(
    name = "Certificates",
    description = "Signed Battery Health Certificates and their verification")
public class CertificateController {

  private final CertificateService certificates;
  private final CustomerLinkService customerLinks;

  public CertificateController(CertificateService certificates, CustomerLinkService customerLinks) {
    this.certificates = certificates;
    this.customerLinks = customerLinks;
  }

  @PostMapping("/appraisals/{id}/certificate")
  @PreAuthorize("hasAnyRole('MANAGER','ADMIN')")
  @Operation(summary = "Issue a signed Battery Health Certificate (MANAGER, ADMIN)")
  public CertificateResponse issue(@PathVariable UUID id, Authentication authentication) {
    return certificates.issue(id, authentication.getName());
  }

  @PostMapping("/appraisals/{id}/customer-link")
  @PreAuthorize("hasAnyRole('APPRAISER','MANAGER','ADMIN')")
  @Operation(summary = "Create a 7-day public customer offer link")
  public CustomerLinkService.CustomerLinkResponse customerLink(
      @PathVariable UUID id, Authentication authentication) {
    return customerLinks.create(id, authentication.getName());
  }

  @GetMapping("/public/certificates/{id}/verify")
  @Operation(
      summary = "Verify a certificate (public)",
      description = "Recomputes the HMAC over the stored payload: VALID, TAMPERED or REVOKED.")
  public VerifyResponse verify(@PathVariable UUID id) {
    return certificates.verify(id);
  }
}

package com.revolt.gateway.certificate;

import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for issued certificates. */
public interface CertificateRepository extends JpaRepository<Certificate, UUID> {

  Optional<Certificate> findByAppraisalId(UUID appraisalId);
}

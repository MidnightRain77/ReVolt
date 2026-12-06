package com.revolt.gateway.certificate;

import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

/** Persistence for public customer links, keyed by the hash of the token. */
public interface CustomerLinkRepository extends JpaRepository<CustomerLink, String> {

  Optional<CustomerLink> findByTokenHash(String tokenHash);
}

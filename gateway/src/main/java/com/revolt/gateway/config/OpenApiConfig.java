package com.revolt.gateway.config;

import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Contact;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.security.SecurityRequirement;
import io.swagger.v3.oas.models.security.SecurityScheme;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/** OpenAPI metadata so Swagger UI documents the bearer flow (CLAUDE.md §5). */
@Configuration
public class OpenApiConfig {

  private static final String SECURITY_SCHEME = "bearerAuth";

  @Bean
  public OpenAPI revoltOpenApi() {
    return new OpenAPI()
        .info(
            new Info()
                .title("ReVolt gateway API")
                .version("v1")
                .description(
                    """
                    State, security and audit for ReVolt battery intelligence.

                    Roles: APPRAISER (vehicles, evidence), MANAGER (also dashboard,
                    alerts, certificates), ADMIN (everything, including demo controls).
                    Authenticate with `POST /api/auth/login`, then send
                    `Authorization: Bearer <accessToken>`.
                    """)
                .contact(new Contact().name("ReVolt")))
        .components(
            new Components()
                .addSecuritySchemes(
                    SECURITY_SCHEME,
                    new SecurityScheme()
                        .type(SecurityScheme.Type.HTTP)
                        .scheme("bearer")
                        .bearerFormat("JWT")))
        .addSecurityItem(new SecurityRequirement().addList(SECURITY_SCHEME));
  }
}

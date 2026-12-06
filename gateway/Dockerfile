# ReVolt gateway image (CLAUDE.md §5, §15).
#
#   docker build -t revolt/gateway:local gateway/
#
# Multi-stage: Maven builds a fat jar, then only the JRE and the jar are shipped. The base images
# are multi-arch, so the same Dockerfile builds linux/arm64 natively on an Apple Silicon Mac and
# linux/amd64 in CI. The runtime runs as uid 1001 with a 512 MB heap (§15 memory budget).

FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build

# Dependency layer first: pom.xml changes rarely, sources change constantly.
COPY pom.xml ./
RUN mvn -B -q -DskipTests dependency:go-offline

COPY src ./src
RUN mvn -B -q -DskipTests package

FROM eclipse-temurin:21-jre AS runtime

ARG GIT_SHA=unknown
LABEL org.opencontainers.image.title="revolt-gateway" \
      org.opencontainers.image.description="ReVolt gateway: state, security and audit" \
      org.opencontainers.image.revision="${GIT_SHA}"

# curl is only present for the healthcheck below.
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 1001 revolt \
 && useradd --system --uid 1001 --gid revolt --no-create-home --home-dir /app revolt

WORKDIR /app
COPY --from=build /build/target/*.jar app.jar

ENV JAVA_TOOL_OPTIONS="-Xmx512m" \
    SPRING_PROFILES_ACTIVE=docker \
    GATEWAY_PORT=8080

USER revolt
EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=5s --start-period=45s --retries=12 \
  CMD curl -fsS http://127.0.0.1:8080/actuator/health/readiness || exit 1

ENTRYPOINT ["java", "-jar", "/app/app.jar"]

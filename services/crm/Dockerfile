# crm data service: XPath 1.0 on the JDK 21 built-in JAXP (javax.xml.xpath). Build context: app/
# No third-party dependencies: the build stage only uses the JDK's own javac and jar.

FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY services/crm/src ./src
RUN set -eu; \
    javac --release 21 -encoding UTF-8 -Xlint:all -d /out/classes $(find src/main/java -name '*.java'); \
    javac --release 21 -encoding UTF-8 -cp /out/classes -d /out/test-classes $(find src/test/java -name '*.java'); \
    jar --create --file /out/crm.jar --main-class com.nexacorp.crm.Server -C /out/classes .

FROM eclipse-temurin:21-jre
ENV DATA_DIR=/opt/nexacorp/data \
    LABS_DIR=/opt/nexacorp/labs \
    STATE_DIR=/var/lib/nexacorp/state
COPY --from=build /out/crm.jar /opt/crm/crm.jar
COPY --from=build /out/test-classes /opt/crm/test-classes
COPY services/crm/run-tests /opt/crm/run-tests
# Baseline documents and this service's six lab datasets (manifests are read by the self-tests).
COPY services/crm/data/baseline/ /opt/nexacorp/data/
COPY labs/auth-customer-portal/data/ /opt/nexacorp/labs/auth-customer-portal/data/
COPY labs/basic-project-year-filter/data/ /opt/nexacorp/labs/basic-project-year-filter/data/
COPY labs/extract-customer-search-union/data/ /opt/nexacorp/labs/extract-customer-search-union/data/
COPY labs/error-revenue-analytics/data/ /opt/nexacorp/labs/error-revenue-analytics/data/
COPY labs/error-password-recovery/data/ /opt/nexacorp/labs/error-password-recovery/data/
COPY labs/second-order-report-builder/data/ /opt/nexacorp/labs/second-order-report-builder/data/
# API labs (PLAN §13)
COPY labs/rest-partner-pin-types/data/ /opt/nexacorp/labs/rest-partner-pin-types/data/
COPY labs/rest-legacy-v1-balance/data/ /opt/nexacorp/labs/rest-legacy-v1-balance/data/
COPY labs/rest-territory-method-override/data/ /opt/nexacorp/labs/rest-territory-method-override/data/
COPY labs/soap-billing-usernametoken/data/ /opt/nexacorp/labs/soap-billing-usernametoken/data/
COPY labs/soap-accounts-fault-detail/data/ /opt/nexacorp/labs/soap-accounts-fault-detail/data/
COPY labs/soap-accounts-namespace-guard/data/ /opt/nexacorp/labs/soap-accounts-namespace-guard/data/
COPY labs/graphql-partner-login-mutation/data/ /opt/nexacorp/labs/graphql-partner-login-mutation/data/
COPY labs/graphql-partner-suggestions/data/ /opt/nexacorp/labs/graphql-partner-suggestions/data/
# Very Hard and Insane labs (PLAN §14)
COPY labs/rest-vh-statements-media-type/data/ /opt/nexacorp/labs/rest-vh-statements-media-type/data/
COPY labs/rest-ins-reseller-client-credentials/data/ /opt/nexacorp/labs/rest-ins-reseller-client-credentials/data/
COPY labs/rest-ins-digest-forecast/data/ /opt/nexacorp/labs/rest-ins-digest-forecast/data/
COPY labs/soap-vh-facility-finder-limits/data/ /opt/nexacorp/labs/soap-vh-facility-finder-limits/data/
COPY labs/soap-ins-credit-escalation/data/ /opt/nexacorp/labs/soap-ins-credit-escalation/data/
COPY labs/graphql-vh-credit-check-batching/data/ /opt/nexacorp/labs/graphql-vh-credit-check-batching/data/
COPY labs/graphql-vh-remittance-import/data/ /opt/nexacorp/labs/graphql-vh-remittance-import/data/
COPY labs/graphql-ins-reseller-impersonation/data/ /opt/nexacorp/labs/graphql-ins-reseller-impersonation/data/
COPY labs/auth-customer-portal/lab-manifest.yaml /opt/nexacorp/labs/auth-customer-portal/
COPY labs/basic-project-year-filter/lab-manifest.yaml /opt/nexacorp/labs/basic-project-year-filter/
COPY labs/extract-customer-search-union/lab-manifest.yaml /opt/nexacorp/labs/extract-customer-search-union/
COPY labs/error-revenue-analytics/lab-manifest.yaml /opt/nexacorp/labs/error-revenue-analytics/
COPY labs/error-password-recovery/lab-manifest.yaml /opt/nexacorp/labs/error-password-recovery/
COPY labs/second-order-report-builder/lab-manifest.yaml /opt/nexacorp/labs/second-order-report-builder/
COPY labs/rest-partner-pin-types/lab-manifest.yaml /opt/nexacorp/labs/rest-partner-pin-types/
COPY labs/rest-legacy-v1-balance/lab-manifest.yaml /opt/nexacorp/labs/rest-legacy-v1-balance/
COPY labs/rest-territory-method-override/lab-manifest.yaml /opt/nexacorp/labs/rest-territory-method-override/
COPY labs/soap-billing-usernametoken/lab-manifest.yaml /opt/nexacorp/labs/soap-billing-usernametoken/
COPY labs/soap-accounts-fault-detail/lab-manifest.yaml /opt/nexacorp/labs/soap-accounts-fault-detail/
COPY labs/soap-accounts-namespace-guard/lab-manifest.yaml /opt/nexacorp/labs/soap-accounts-namespace-guard/
COPY labs/graphql-partner-login-mutation/lab-manifest.yaml /opt/nexacorp/labs/graphql-partner-login-mutation/
COPY labs/graphql-partner-suggestions/lab-manifest.yaml /opt/nexacorp/labs/graphql-partner-suggestions/
COPY labs/rest-vh-statements-media-type/lab-manifest.yaml /opt/nexacorp/labs/rest-vh-statements-media-type/
COPY labs/rest-ins-reseller-client-credentials/lab-manifest.yaml /opt/nexacorp/labs/rest-ins-reseller-client-credentials/
COPY labs/rest-ins-digest-forecast/lab-manifest.yaml /opt/nexacorp/labs/rest-ins-digest-forecast/
COPY labs/soap-vh-facility-finder-limits/lab-manifest.yaml /opt/nexacorp/labs/soap-vh-facility-finder-limits/
COPY labs/soap-ins-credit-escalation/lab-manifest.yaml /opt/nexacorp/labs/soap-ins-credit-escalation/
COPY labs/graphql-vh-credit-check-batching/lab-manifest.yaml /opt/nexacorp/labs/graphql-vh-credit-check-batching/
COPY labs/graphql-vh-remittance-import/lab-manifest.yaml /opt/nexacorp/labs/graphql-vh-remittance-import/
COPY labs/graphql-ins-reseller-impersonation/lab-manifest.yaml /opt/nexacorp/labs/graphql-ins-reseller-impersonation/
RUN chmod 0755 /opt/crm/run-tests \
    && chmod -R a+rX /opt/crm /opt/nexacorp \
    && mkdir -p /var/lib/nexacorp/state \
    && chown 10001:10001 /var/lib/nexacorp/state
USER 10001:10001
EXPOSE 8700
CMD ["java", "-jar", "/opt/crm/crm.jar"]

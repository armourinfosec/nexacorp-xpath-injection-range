# NexaCorp intranet data service: PHP 8.4 with ext-dom (DOMXPath on libxml2), served by Apache + mod_php.
# No Composer and no third-party code. Build context: app/.
#   docker build -f services/intranet/Dockerfile -t nexacorp-xpath-injection-range/intranet:1.0 .
# Runs as www-data (uid 33) on a read-only root. Writable: /tmp, /var/run/apache2, /var/lock/apache2 (tmpfs)
# and /var/lib/nexacorp/state (volume).
FROM php:8.4.27-apache

ENV APACHE_RUN_USER=www-data \
    APACHE_RUN_GROUP=www-data \
    APACHE_RUN_DIR=/var/run/apache2 \
    APACHE_LOCK_DIR=/var/lock/apache2 \
    APACHE_PID_FILE=/tmp/apache2.pid \
    APACHE_LOG_DIR=/var/log/apache2 \
    NEXACORP_DEFAULT_MODE=vulnerable \
    DATA_DIR=/opt/nexacorp/data \
    LABS_DIR=/opt/nexacorp/labs \
    STATE_DIR=/var/lib/nexacorp/state \
    RUNTIME_DIR=/tmp/nexacorp

COPY services/intranet/apache/apache2.conf /etc/apache2/apache2.conf
COPY services/intranet/php/intranet.ini /usr/local/etc/php/conf.d/zz-intranet.ini

COPY services/intranet/src /opt/intranet/src
COPY services/intranet/public/index.php /opt/intranet/public/index.php
COPY services/intranet/schemas /opt/intranet/schemas
COPY services/intranet/tests /opt/intranet/tests

COPY services/intranet/data/baseline /opt/nexacorp/data
COPY labs/basic-department-lookup/data /opt/nexacorp/labs/basic-department-lookup/data
COPY labs/blind-document-search/data /opt/nexacorp/labs/blind-document-search/data
COPY labs/xpath1-expert-search-axes/data /opt/nexacorp/labs/xpath1-expert-search-axes/data
COPY labs/api-document-search/data /opt/nexacorp/labs/api-document-search/data
# API labs (PLAN §13)
COPY labs/rest-department-field-selection/data /opt/nexacorp/labs/rest-department-field-selection/data
COPY labs/rest-document-feed-cursor/data /opt/nexacorp/labs/rest-document-feed-cursor/data
COPY labs/rest-search-content-types/data /opt/nexacorp/labs/rest-search-content-types/data
COPY labs/soap-records-document-array/data /opt/nexacorp/labs/soap-records-document-array/data
COPY labs/soap-records-cdata-filter/data /opt/nexacorp/labs/soap-records-cdata-filter/data
COPY labs/graphql-document-metadata/data /opt/nexacorp/labs/graphql-document-metadata/data
COPY labs/graphql-saved-watch-input/data /opt/nexacorp/labs/graphql-saved-watch-input/data
COPY labs/graphql-xml-criteria-scalar/data /opt/nexacorp/labs/graphql-xml-criteria-scalar/data
# Very Hard and Insane API labs (PLAN §14)
COPY labs/rest-vh-records-import-xml/data /opt/nexacorp/labs/rest-vh-records-import-xml/data
COPY labs/rest-ins-archive-hypermedia/data /opt/nexacorp/labs/rest-ins-archive-hypermedia/data
COPY labs/soap-vh-retention-encoding/data /opt/nexacorp/labs/soap-vh-retention-encoding/data
COPY labs/soap-ins-sealed-records-index/data /opt/nexacorp/labs/soap-ins-sealed-records-index/data
COPY labs/soap-ins-records-alerts/data /opt/nexacorp/labs/soap-ins-records-alerts/data
COPY labs/graphql-vh-retention-rule-errors/data /opt/nexacorp/labs/graphql-vh-retention-rule-errors/data
COPY labs/graphql-ins-legal-reviewer-pass/data /opt/nexacorp/labs/graphql-ins-legal-reviewer-pass/data
COPY labs/graphql-ins-revision-officer/data /opt/nexacorp/labs/graphql-ins-revision-officer/data

RUN set -eux; \
    rm -rf /var/www/html; \
    mkdir -p /var/lib/nexacorp/state; \
    chown 33:33 /var/lib/nexacorp/state; \
    chmod 0750 /var/lib/nexacorp/state; \
    chown -R root:root /opt/intranet /opt/nexacorp; \
    chmod -R u=rwX,go=rX /opt/intranet /opt/nexacorp; \
    apache2 -t; \
    php -l /opt/intranet/public/index.php; \
    for f in $(find /opt/intranet/src /opt/intranet/tests -name '*.php'); do php -l "$f"; done

WORKDIR /opt/intranet
USER 33:33
EXPOSE 8700
STOPSIGNAL SIGWINCH
CMD ["apache2-foreground"]

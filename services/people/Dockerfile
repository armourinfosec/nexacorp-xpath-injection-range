# people: NexaCorp directory, identity and organisation data service (XPath 1.0 on libxml2 via lxml).
# Build context is app/:
#   docker build -f services/people/Dockerfile -t nexacorp-xpath-injection-range/people:1.0 .
# Runs as uid 10001 on a read-only root filesystem; only /tmp (tmpfs) and the state volume are writable.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/opt/people \
    NEXACORP_DEFAULT_MODE=vulnerable \
    DATA_DIR=/opt/nexacorp/data \
    LABS_DIR=/opt/nexacorp/labs \
    STATE_DIR=/var/lib/nexacorp/state

COPY services/people/requirements.txt /tmp/requirements.txt
RUN pip install --only-binary=:all: -r /tmp/requirements.txt && rm /tmp/requirements.txt

# Application code and its tests
COPY services/people/directory_service /opt/people/directory_service
COPY services/people/tests /opt/people/tests

# Baseline documents of the non-lab pages, and the datasets of this service's labs (read-only)
COPY services/people/data/baseline /opt/nexacorp/data
COPY labs/auth-employee-signin/data /opt/nexacorp/labs/auth-employee-signin/data
COPY labs/basic-employee-directory/data /opt/nexacorp/labs/basic-employee-directory/data
COPY labs/extract-profile-sections/data /opt/nexacorp/labs/extract-profile-sections/data
COPY labs/blind-username-availability/data /opt/nexacorp/labs/blind-username-availability/data
COPY labs/xpath1-org-chart-traversal/data /opt/nexacorp/labs/xpath1-org-chart-traversal/data
COPY labs/second-order-saved-searches/data /opt/nexacorp/labs/second-order-saved-searches/data
COPY labs/api-employee-lookup/data /opt/nexacorp/labs/api-employee-lookup/data
# API labs (PLAN §13)
COPY labs/rest-site-directory-path/data /opt/nexacorp/labs/rest-site-directory-path/data
COPY labs/rest-batch-employee-cards/data /opt/nexacorp/labs/rest-batch-employee-cards/data
COPY labs/rest-internal-headcount-count/data /opt/nexacorp/labs/rest-internal-headcount-count/data
COPY labs/soap-hr-find-employees/data /opt/nexacorp/labs/soap-hr-find-employees/data
COPY labs/soap-hr-legacy-soapaction/data /opt/nexacorp/labs/soap-hr-legacy-soapaction/data
COPY labs/soap-hr-profile-soap12/data /opt/nexacorp/labs/soap-hr-profile-soap12/data
COPY labs/graphql-department-staff/data /opt/nexacorp/labs/graphql-department-staff/data
COPY labs/graphql-username-aliases/data /opt/nexacorp/labs/graphql-username-aliases/data
COPY labs/graphql-employee-filter-json/data /opt/nexacorp/labs/graphql-employee-filter-json/data
COPY labs/rest-vh-badge-sync-oracle/data /opt/nexacorp/labs/rest-vh-badge-sync-oracle/data
COPY labs/rest-vh-skills-matrix-no-quotes/data /opt/nexacorp/labs/rest-vh-skills-matrix-no-quotes/data
COPY labs/rest-ins-payroll-export-batch/data /opt/nexacorp/labs/rest-ins-payroll-export-batch/data
COPY labs/soap-vh-payrun-diagnostics/data /opt/nexacorp/labs/soap-vh-payrun-diagnostics/data
COPY labs/soap-vh-starter-import-file/data /opt/nexacorp/labs/soap-vh-starter-import-file/data
COPY labs/soap-ins-payroll-supervisor/data /opt/nexacorp/labs/soap-ins-payroll-supervisor/data
COPY labs/graphql-vh-nested-employee-filter/data /opt/nexacorp/labs/graphql-vh-nested-employee-filter/data
COPY labs/graphql-ins-directory-card-tag/data /opt/nexacorp/labs/graphql-ins-directory-card-tag/data

# Snapshots of mutable lab data (saved searches, onboarding) and the audit log live on this volume only.
RUN mkdir -p /var/lib/nexacorp/state && chown 10001:10001 /var/lib/nexacorp/state

WORKDIR /opt/people
USER 10001:10001
EXPOSE 8700
CMD ["gunicorn", "-w", "1", "--threads", "8", "--timeout", "15", "-b", "0.0.0.0:8700", \
     "directory_service.server:create_app()"]

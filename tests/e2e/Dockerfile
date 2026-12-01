# End-to-end tests (profile "test"): drive NexaCorp Portal through the gateway like a learner, and read lab state
# from the validator. Runs inside the throwaway test project started by ./nexacorp test.
FROM python:3.12-slim
RUN pip install --no-cache-dir pytest==8.3.5 requests==2.32.5 pyyaml==6.0.2
COPY tests/e2e /opt/e2e
COPY labs /opt/nexacorp/labs
USER 10001:10001
WORKDIR /opt/e2e
ENTRYPOINT ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "/opt/e2e"]

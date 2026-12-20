# Prefect from its official image, pinned, with a thin start script for Railway. The same image
# runs the server (PREFECT_ROLE=server) and the process worker (PREFECT_ROLE=worker).
# Bump the tag to upgrade: database migrations run on the server's next boot.
FROM prefecthq/prefect:3.9.8-python3.12

COPY railway/ /opt/railway/
RUN chmod 0755 /opt/railway/entrypoint.sh && \
    python3 -m py_compile /opt/railway/check.py /opt/railway/seed.py /opt/railway/notice.py

# -s: on Railway the start command is not PID 1, so tini registers as a subreaper to reap
# the processes flow runs leave behind.
ENTRYPOINT ["/usr/bin/tini", "-s", "-g", "--", "/opt/railway/entrypoint.sh"]
CMD []

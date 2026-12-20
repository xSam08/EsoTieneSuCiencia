FROM postgres:15-alpine
COPY migrate.sh /migrations/migrate.sh
COPY migrations/ /migrations/sql/
ENTRYPOINT ["/bin/sh", "/migrations/migrate.sh"]
COPY tests/ /migrations/tests/

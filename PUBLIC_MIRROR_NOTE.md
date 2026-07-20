# Public mirror — sanitized

This is a **sanitized public mirror** of the Annotet Pulse QA Automation project,
published so the team can read the framework without GitHub org access.

**Removed / redacted for public safety:**
- All credentials and `.env` files (never included).
- Internal hostnames -> `*.example.internal` placeholders.
- Database hosts -> `<DB_HOST>`, DB user -> `<DB_USER>`.
- Hardcoded secrets -> `<REDACTED_PASSWORD>`.
- Employee names -> `<APP_OWNER>` / `<BUSINESS_OWNER>`.
- Captured run data, logs, screenshots, CSVs, and reports are excluded.

To run against a real environment, copy `.env.example` to `.env` and fill in your own
values. See `README.md` for the workflow.

# Server MCP failure diagnostics

Source-only change. Existing authorization, root ownership checks, request limits, sudo binding, operation dispatch and rejection semantics remain in place. Failure replies carry the MCP-generated request ID; detailed root/executor reasons are in local AUTHPRIV syslog under `universal-server-mcp`. Existing root result audit line format is retained. The app writes sanitized failure metadata to its existing service journal. No raw requests, paths, exception text, stdout/stderr, command arguments, credentials, or environment are added to logs. Existing command output response behavior is unchanged.

Examples: `journalctl -t universal-server-mcp --since '-15 min'` and `journalctl -u <existing-server-mcp-unit> --since '-15 min'` (administrator access only). A request may have failed after a filesystem mutation (e.g. directory fsync); check state before retrying. Do not retry automatically. A pre-profile or malformed request can lack a trusted correlation ID. If local logging is unavailable, the denial remains in force.

Preserves the already-running 120-second limit response `TIMEOUT_MAX_120_SECONDS`, previously absent from this source snapshot. No deployment bindings, authentication, target identities or signing policy are modified. Host-specific extensions must be retained. Oracle's separate runtime profile is not included in the existing four-target signed release contract and must be reconciled separately before any rollout.

## Existing limits and distinct diagnostics

- 64 argv items: ARGV_TOO_MANY_ITEMS; 4096 characters per item: ARGUMENT_TOO_LONG. Existing thresholds unchanged. Kernel E2BIG: OS_ARGUMENT_LIST_TOO_LONG.
- Root input maximum 1,100,000 bytes: REQUEST_TOO_LARGE at transport before sudo and independently rejected at root. Empty request is separately logged. Existing decoded content maximum 1 MiB is unchanged; JSON/base64 overhead can reach the wire limit earlier.
- Command timeout 1–120 seconds: INVALID_TIMEOUT, TIMEOUT_MAX_120_SECONDS or TIMEOUT (actual expiration). Helper transport timeout 140 seconds: ROOT_HELPER_TIMEOUT. A timeout does not guarantee that all descendants stopped or that no side effects occurred; inspect runtime before retry. No automatic retries.
- These are existing bounds, not new authorization or increased limits. External client/gateway timeouts before receipt by this service are outside its logging visibility.

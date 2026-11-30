# Universal Server Management MCP core — runtime verification

Date: 2026-11-30
Scope: shared executor and root helper on five existing server-management targets. Evidence only; no deployment trigger or release attestation.

## Exact runtime SHA-256

- `admin_executor.py`: `a9aad9302782179b357c33cc117a760eb444c2e98c11102fa7d888304c9fe6bc`
- `root_helper.py`: `2bd2208bc3a851ed16140d4b93b8fa7574bcebd52d5217f66057542b36167b14`

All five targets returned the same pair of hashes after owner activation. Live checks passed on all five: ordinary file write and exact readback, canary removal, bounded source read, denial of self-modification through the tested permission-change operation, denial of credential-file read through the dedicated file-read operation, and absence of Linux immutable capability in the command child. Host-local profile bindings and existing application extensions were retained. These tests are scoped runtime checks, not a comprehensive security audit.

Source code synchronization is not asserted by this evidence commit. No credentials, private host configuration or runtime access details are included.

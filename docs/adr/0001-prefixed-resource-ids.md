# 0001 — Type-prefixed resource IDs across the HTTP API and event contracts

`planning/06_CONTRACTS_AND_DATA.md` (`BR-9`) states that entity IDs are server-generated UUIDv7 strings, while `C-02` (`contracts/events.schema.json`, `contracts/agent/*.schema.json`) already enforces type-prefixed alphanumeric patterns (`^run_[0-9A-Za-z]+$`, `^clm_[0-9A-Za-z]+$`, `^brf_[0-9A-Za-z]+$`, `^chk_[0-9A-Za-z]+$`, `^src_[0-9A-Za-z]+$`, `^scn_[0-9A-Za-z]+$`, `^per_[0-9A-Za-z]+$`, `^st_[0-9A-Za-z]+$`). We standardize all API and database resource identifiers on type-prefixed strings (`<prefix>_<alphanumeric-body>`, e.g., `ws_`, `usr_`, `std_`, `scn_`, `src_`, `chk_`, `run_`, `brf_`, `clm_`, `cit_`, `int_`, `trn_`, `per_`, `st_`) backed by a sortable UUIDv7/ULID-compatible alphanumeric suffix rather than bare UUIDs.

- **Considered Options**:
  - **Bare hyphenated UUIDv7 (`format: uuid`)**: Matches `BR-9` literally, but breaks `C-02` regex patterns (`^run_[0-9A-Za-z]+$`) and loses immediate type clarity in logs, URLs, and polymorphic `Citation.target_id` references (`CHUNK`, `PANEL_STAT`, `RESPONSE`).
  - **Type-prefixed alphanumeric IDs (`<prefix>_<body_alnum>`)**: Aligns `contracts/openapi.yaml` (`C-01`) and database models (`BE-01`) with `C-02` without modifying any shipped `C-02` schema or golden fixture, while preserving time-sortability via an alphanumeric UUIDv7/ULID encoding.
- **Consequences**:
  - Database primary and foreign keys in `BE-01` store `varchar` prefixed IDs (`<prefix>_<26+ alnum>`) rather than native Postgres `uuid` columns.
  - Polymorphic targets (`Citation.target_id`) and URL path parameters are self-identifying and prevent accidental cross-entity ID confusion.

---
name: Integration tests must hit a real database
description: rule the user enforced after a production migration broke despite green mocked tests
type: feedback
---

Integration tests for the data layer must hit a real database (a containerised Postgres is fine). Mocked database tests are not enough.

**Why:** Last quarter a migration passed all mocked tests because the mocks did not enforce the real `NOT NULL` constraints, then failed in production on the first row that violated them.

**How to apply:** When generating new tests for anything that touches the DB, default to `testcontainers` rather than `sqlmock` or hand-rolled mocks. If the user explicitly asks for a mocked unit test for a pure function above the data layer, that is fine.

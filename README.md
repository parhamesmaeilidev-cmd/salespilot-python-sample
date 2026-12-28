# SalesPilot | SQLite history excerpt

A limited code sample, not the desktop application. `history.py` extracts the revision log function from the local Python service. `schema.sql` includes the state and history tables only. No user records, accounts or live data are included.

The caller supplies a connection and manages transactions. For sequential revisions, the retention rule keeps the last 50. Gaps can result in fewer rows. These are revision numbers, not days. The state table stores a serialized workspace, not a separate table per product.

Run `python -m unittest -v` with Python 3.10+ in this folder. The three tests written for this sample use an in-memory SQLite database. They do not test the full product.

[Browser demonstration](https://parhamesmaeilidev-cmd.github.io/salespilot/#demo)

## Scope and permission

The full desktop application remains private. This excerpt and its tests are shared for technical evaluation, not as an open-source release. See [LICENSE](LICENSE). Prepared with AI assistance.

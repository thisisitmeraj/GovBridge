# M6.9 Security Findings

Focused recovery-security tests cover concurrent lock ownership, current-revision revalidation, active executor protection, expired approval rejection, and idempotent recovery audit semantics.

Run: `pytest -q tests/persistence/test_recovery_security.py`

The tests intentionally remain persistence-local and synthetic. They do not authorize provider calls or external transactions.

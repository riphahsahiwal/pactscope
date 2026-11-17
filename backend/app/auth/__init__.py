"""Authentication.

M0 Gate 1 uses a LOCAL-ONLY JWT stub (see ``local.py``). Real Supabase
Auth replaces it in Gate 2. The stub is never used outside ``APP_ENV=local``
for token issuance, and token verification always checks the signature.
"""

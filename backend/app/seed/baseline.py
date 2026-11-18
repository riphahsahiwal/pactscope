"""The development baseline seed (shared).

The fixed identities from ``scripts/seed.py`` (M0): one synthetic
organisation, one synthetic user, one synthetic contract. They are
defined here so that both the seed script and the Domain B recovery
drill (recreate the baseline users into a restored database) use the
same values. ``scripts/seed.py`` imports this module.
"""

from psycopg import Connection

DEV_ORG_ID = "33333333-3333-3333-3333-333333333333"
DEV_USER_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc"
DEV_CONTRACT_ID = "c0ffee00-0000-4000-8000-0000000000e1"
DEV_ORG_NAME = "Synthetic Review Org"
DEV_ORG_SLUG = "synthetic-review-org"
DEV_USER_EMAIL = "synthetic-reviewer@example.invalid"
DEV_CONTRACT_TITLE = "Synthetic Service Agreement (seed)"


def seed_dev_baseline(conn: Connection) -> dict[str, int]:
    """Insert the dev baseline rows (idempotent). Returns row counts."""
    counts = {"users": 0, "organizations": 0, "members": 0, "contracts": 0}
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING",
            (DEV_USER_ID, DEV_USER_EMAIL),
        )
        counts["users"] += cur.rowcount
        cur.execute(
            "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s) "
            "ON CONFLICT (id) DO NOTHING",
            (DEV_ORG_ID, DEV_ORG_NAME, DEV_ORG_SLUG),
        )
        counts["organizations"] += cur.rowcount
        cur.execute(
            "INSERT INTO organization_members (organization_id, user_id, role) "
            "VALUES (%s, %s, 'reviewer') ON CONFLICT (organization_id, user_id) DO NOTHING",
            (DEV_ORG_ID, DEV_USER_ID),
        )
        counts["members"] += cur.rowcount
        cur.execute(
            "INSERT INTO contracts (id, organization_id, title, contract_type, status) "
            "VALUES (%s, %s, %s, 'service_agreement', 'draft') ON CONFLICT (id) DO NOTHING",
            (DEV_CONTRACT_ID, DEV_ORG_ID, DEV_CONTRACT_TITLE),
        )
        counts["contracts"] += cur.rowcount
    return counts

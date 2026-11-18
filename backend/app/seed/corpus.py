"""Synthetic contract corpus (Phase L3).

A structured, fully synthetic contract dataset for the future
PactScope ingestion and risk-analysis pipeline. Everything is invented:
no real company, person, contract, or legal conclusion. Page texts live
in ``corpus_texts.py`` (single source of truth); this module defines the
structure, materialises the fixture files, builds the manifest, and
seeds the database idempotently.

Record identity is deterministic: every id is ``uuid5`` over a fixed
namespace and a human-readable name, so the corpus is byte-identical
on every run and every machine. Seeding uses ``ON CONFLICT DO NOTHING``
with those fixed ids, so re-running never duplicates or changes rows.

What the corpus contains:
- 3 synthetic organisations, 4 synthetic users (tenant-isolation
  testing: each organisation's users see only that organisation).
- 3 contracts: an NDA (3 pages, 2 versions), a master services
  agreement (5 pages, 1 version), a supply agreement (4 pages,
  2 versions) — 19 pages in total.
- Document versions with page counts, SHA-256 hashes (of the
  concatenated page bytes), file sizes, statuses, and audit events.

The corpus does NOT implement upload, extraction, clause
classification, or risk analysis. Those are M1+ work.
"""

import hashlib
import json
import uuid
from pathlib import Path
from typing import TypedDict

from psycopg import Connection

from app.seed.corpus_texts import PAGES

NAMESPACE = uuid.UUID("5f4a3b2c-1d0e-4f5a-9b8c-7d6e5f4a3b2c")
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
MANIFEST_PATH = Path(__file__).resolve().parent / "manifest.json"
STORAGE_BUCKET = "pactscope-corpus"


class OrganizationSpec(TypedDict):
    key: str
    name: str
    slug: str


class UserSpec(TypedDict):
    key: str
    email: str
    org: str
    role: str


class VersionSpec(TypedDict):
    number: int
    extraction_status: str
    pages: list[str]


class ContractSpec(TypedDict):
    key: str
    org: str
    title: str
    contract_type: str
    counterparty: str
    governing_law: str
    status: str
    created_by: str
    versions: list[VersionSpec]


ORGANIZATIONS: list[OrganizationSpec] = [
    {"key": "meridian", "name": "Meridian Fabricators Ltd", "slug": "meridian-fabricators"},
    {"key": "northwind", "name": "Northwind Trading Co", "slug": "northwind-trading"},
    {"key": "bluepeak", "name": "BluePeak Logistics Ltd", "slug": "bluepeak-logistics"},
]

USERS: list[UserSpec] = [
    {
        "key": "meridian-owner",
        "email": "synthetic-operator-a@example.invalid",
        "org": "meridian",
        "role": "owner",
    },
    {
        "key": "meridian-reviewer",
        "email": "synthetic-reviewer-meridian@example.invalid",
        "org": "meridian",
        "role": "reviewer",
    },
    {
        "key": "northwind-owner",
        "email": "synthetic-operator-b@example.invalid",
        "org": "northwind",
        "role": "owner",
    },
    {
        "key": "bluepeak-owner",
        "email": "synthetic-operator-c@example.invalid",
        "org": "bluepeak",
        "role": "owner",
    },
]

CONTRACTS: list[ContractSpec] = [
    {
        "key": "mutual-nda",
        "org": "meridian",
        "title": "Mutual Non-Disclosure Agreement",
        "contract_type": "nda",
        "counterparty": "Northwind Trading Co",
        "governing_law": "England and Wales",
        "status": "ready",
        "created_by": "meridian-owner",
        "versions": [
            {
                "number": 1,
                "extraction_status": "complete",
                "pages": ["nda-v1-p1", "nda-v1-p2", "nda-v1-p3"],
            },
            {
                "number": 2,
                "extraction_status": "complete",
                "pages": ["nda-v2-p1", "nda-v2-p2", "nda-v2-p3"],
            },
        ],
    },
    {
        "key": "master-services",
        "org": "northwind",
        "title": "Master Services Agreement",
        "contract_type": "service_agreement",
        "counterparty": "Meridian Fabricators Ltd",
        "governing_law": "England and Wales",
        "status": "ready",
        "created_by": "northwind-owner",
        "versions": [
            {
                "number": 1,
                "extraction_status": "complete",
                "pages": ["msa-v1-p1", "msa-v1-p2", "msa-v1-p3", "msa-v1-p4", "msa-v1-p5"],
            },
        ],
    },
    {
        "key": "supply-agreement",
        "org": "bluepeak",
        "title": "Supply Agreement",
        "contract_type": "supply_agreement",
        "counterparty": "Northwind Trading Co",
        "governing_law": "Singapore",
        "status": "processing",
        "created_by": "bluepeak-owner",
        "versions": [
            {
                "number": 1,
                "extraction_status": "complete",
                "pages": ["supply-v1-p1", "supply-v1-p2", "supply-v1-p3", "supply-v1-p4"],
            },
            {
                "number": 2,
                "extraction_status": "pending",
                "pages": ["supply-v2-p1", "supply-v2-p2", "supply-v2-p3", "supply-v2-p4"],
            },
        ],
    },
]


def corpus_id(kind: str, key: str) -> uuid.UUID:
    """Deterministic id for a corpus record."""
    return uuid.uuid5(NAMESPACE, f"pactscope-corpus:{kind}:{key}")


def page_file_path(page_key: str) -> Path:
    """Fixture file for a page: fixtures/<contract>/v<version>/page-<n>.txt."""
    contract, version, page = page_key.split("-")
    return FIXTURE_DIR / contract / f"v{version[1:]}" / f"page-{page[1:]}.txt"


def version_document_bytes(page_keys: list[str]) -> bytes:
    """A version's document bytes: its page texts concatenated in order."""
    return b"".join(PAGES[key].encode("utf-8") for key in page_keys)


def build_manifest() -> dict:
    """Build the manifest from the spec and page texts (no disk reads)."""
    files = []
    for page_key, text in sorted(PAGES.items()):
        data = text.encode("utf-8")
        files.append(
            {
                "path": str(page_file_path(page_key).relative_to(FIXTURE_DIR)),
                "page_key": page_key,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
            }
        )
    contracts = []
    for contract in CONTRACTS:
        versions = []
        for version in contract["versions"]:
            doc = version_document_bytes(version["pages"])
            versions.append(
                {
                    "number": version["number"],
                    "id": str(corpus_id("version", f"{contract['key']}-v{version['number']}")),
                    "page_keys": version["pages"],
                    "page_count": len(version["pages"]),
                    "sha256": hashlib.sha256(doc).hexdigest(),
                    "file_size_bytes": len(doc),
                    "storage_object_key": f"corpus/{contract['key']}/v{version['number']}.txt",
                    "extraction_status": version["extraction_status"],
                }
            )
        contracts.append(
            {
                "key": contract["key"],
                "id": str(corpus_id("contract", contract["key"])),
                "organization": contract["org"],
                "title": contract["title"],
                "contract_type": contract["contract_type"],
                "counterparty": contract["counterparty"],
                "governing_law": contract["governing_law"],
                "status": contract["status"],
                "versions": versions,
            }
        )
    return {
        "corpus": "pactscope-synthetic-corpus",
        "version": 1,
        "storage_bucket": STORAGE_BUCKET,
        "organizations": [
            {
                "key": o["key"],
                "id": str(corpus_id("org", o["key"])),
                "name": o["name"],
                "slug": o["slug"],
            }
            for o in ORGANIZATIONS
        ],
        "users": [
            {
                "key": u["key"],
                "id": str(corpus_id("user", u["key"])),
                "email": u["email"],
                "org": u["org"],
                "role": u["role"],
            }
            for u in USERS
        ],
        "contracts": contracts,
        "files": files,
        "counts": {
            "organizations": len(ORGANIZATIONS),
            "users": len(USERS),
            "contracts": len(CONTRACTS),
            "versions": sum(len(c["versions"]) for c in CONTRACTS),
            "pages": len(PAGES),
            "audit_events": len(CONTRACTS) * 2 + sum(len(c["versions"]) for c in CONTRACTS),
        },
    }


def baseline_ids() -> set[uuid.UUID]:
    """Every id the corpus owns (retention must never delete these)."""
    manifest = build_manifest()
    ids = set()
    for org in manifest["organizations"]:
        ids.add(uuid.UUID(org["id"]))
    for user in manifest["users"]:
        ids.add(uuid.UUID(user["id"]))
        ids.add(corpus_id("member", f"{user['org']}:{user['key']}"))
    for contract in manifest["contracts"]:
        ids.add(uuid.UUID(contract["id"]))
        for version in contract["versions"]:
            ids.add(uuid.UUID(version["id"]))
            for page_key in version["page_keys"]:
                ids.add(corpus_id("page", page_key))
    for contract in manifest["contracts"]:
        for event_kind in ("contract.created", "document.uploaded"):
            ids.add(corpus_id("audit", f"{contract['key']}:{event_kind}"))
        for version in contract["versions"]:
            ids.add(
                corpus_id(
                    "audit", f"{contract['key']}:v{version['number']}:document.version_created"
                )
            )
    return ids


def materialise_fixtures() -> dict:
    """Write every page text to its fixture file and the manifest to disk.

    Returns {"files_written": n, "manifest": path}. Idempotent: files are
    rewritten byte-identically, so re-running changes nothing.
    """
    written = 0
    for page_key, text in PAGES.items():
        path = page_file_path(page_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
        written += 1
    manifest = build_manifest()
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"files_written": written, "manifest": str(MANIFEST_PATH)}


def verify_fixtures(manifest: dict | None = None) -> dict:
    """Check every fixture file exists and matches the manifest hash.

    Returns {"checked": n, "missing": [...], "corrupted": [...]}.
    Missing/corrupted are relative fixture paths.
    """
    manifest = manifest or build_manifest()
    missing: list[str] = []
    corrupted: list[str] = []
    for entry in manifest["files"]:
        path = FIXTURE_DIR / entry["path"]
        if not path.exists():
            missing.append(entry["path"])
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != entry["sha256"]:
            corrupted.append(entry["path"])
    return {"checked": len(manifest["files"]), "missing": missing, "corrupted": corrupted}


def seed_corpus(conn: Connection, *, verify: bool = True) -> dict[str, int]:
    """Seed the corpus into the database (idempotent).

    ``conn`` is a psycopg connection (autocommit). Fixture integrity is
    verified first unless ``verify`` is False. Returns per-table
    inserted-row counts (re-runs insert 0).
    """
    if verify:
        result = verify_fixtures()
        if result["missing"] or result["corrupted"]:
            raise ValueError(
                f"Corpus fixtures failed integrity check: "
                f"missing={result['missing']} corrupted={result['corrupted']}"
            )
    counts = {
        "users": 0,
        "organizations": 0,
        "members": 0,
        "contracts": 0,
        "versions": 0,
        "pages": 0,
        "audit_events": 0,
    }
    with conn.cursor() as cur:
        for org in ORGANIZATIONS:
            cur.execute(
                "INSERT INTO organizations (id, name, slug) VALUES (%s, %s, %s) "
                "ON CONFLICT (id) DO NOTHING",
                (str(corpus_id("org", org["key"])), org["name"], org["slug"]),
            )
            counts["organizations"] += cur.rowcount
        for user in USERS:
            cur.execute(
                "INSERT INTO auth.users (id, email) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING",
                (str(corpus_id("user", user["key"])), user["email"]),
            )
            counts["users"] += cur.rowcount
            cur.execute(
                "INSERT INTO organization_members (id, organization_id, user_id, role) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO NOTHING",
                (
                    str(corpus_id("member", f"{user['org']}:{user['key']}")),
                    str(corpus_id("org", user["org"])),
                    str(corpus_id("user", user["key"])),
                    user["role"],
                ),
            )
            counts["members"] += cur.rowcount
        for contract in CONTRACTS:
            contract_id = corpus_id("contract", contract["key"])
            cur.execute(
                "INSERT INTO contracts (id, organization_id, title, contract_type, "
                "counterparty_name, governing_law, status, created_by) VALUES "
                "(%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING",
                (
                    str(contract_id),
                    str(corpus_id("org", contract["org"])),
                    contract["title"],
                    contract["contract_type"],
                    contract["counterparty"],
                    contract["governing_law"],
                    contract["status"],
                    str(corpus_id("user", contract["created_by"])),
                ),
            )
            counts["contracts"] += cur.rowcount
            for version in contract["versions"]:
                version_id = corpus_id("version", f"{contract['key']}-v{version['number']}")
                doc = version_document_bytes(version["pages"])
                cur.execute(
                    "INSERT INTO document_versions (id, contract_id, version_number, "
                    "original_filename, storage_bucket, storage_object_key, mime_type, "
                    "file_size_bytes, sha256, page_count, extraction_status, created_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (id) DO NOTHING",
                    (
                        str(version_id),
                        str(contract_id),
                        version["number"],
                        f"{contract['key']}-v{version['number']}.txt",
                        STORAGE_BUCKET,
                        f"corpus/{contract['key']}/v{version['number']}.txt",
                        "text/plain",
                        len(doc),
                        hashlib.sha256(doc).hexdigest(),
                        len(version["pages"]),
                        version["extraction_status"],
                        str(corpus_id("user", contract["created_by"])),
                    ),
                )
                counts["versions"] += cur.rowcount
                for number, page_key in enumerate(version["pages"], start=1):
                    cur.execute(
                        "INSERT INTO document_pages (id, document_version_id, page_number, "
                        "text_content, extraction_quality) VALUES (%s, %s, %s, %s, %s) "
                        "ON CONFLICT (document_version_id, page_number) DO NOTHING",
                        (
                            str(corpus_id("page", page_key)),
                            str(version_id),
                            number,
                            PAGES[page_key],
                            "good",
                        ),
                    )
                    counts["pages"] += cur.rowcount
            for event_kind in ("contract.created", "document.uploaded"):
                cur.execute(
                    "INSERT INTO audit_events (id, organization_id, actor_user_id, "
                    "event_type, resource_type, resource_id, metadata) VALUES "
                    "(%s, %s, %s, %s, %s, %s, %s::jsonb) ON CONFLICT (id) DO NOTHING",
                    (
                        str(corpus_id("audit", f"{contract['key']}:{event_kind}")),
                        str(corpus_id("org", contract["org"])),
                        str(corpus_id("user", contract["created_by"])),
                        event_kind,
                        "contract",
                        str(contract_id),
                        json.dumps({"contract_key": contract["key"]}),
                    ),
                )
                counts["audit_events"] += cur.rowcount
            for version in contract["versions"]:
                cur.execute(
                    "INSERT INTO audit_events (id, organization_id, actor_user_id, "
                    "event_type, resource_type, resource_id, metadata) VALUES "
                    "(%s, %s, %s, %s, %s, %s, %s::jsonb) ON CONFLICT (id) DO NOTHING",
                    (
                        str(
                            corpus_id(
                                "audit",
                                f"{contract['key']}:v{version['number']}:document.version_created",
                            )
                        ),
                        str(corpus_id("org", contract["org"])),
                        str(corpus_id("user", contract["created_by"])),
                        "document.version_created",
                        "document_version",
                        str(corpus_id("version", f"{contract['key']}-v{version['number']}")),
                        json.dumps({"contract_key": contract["key"], "version": version["number"]}),
                    ),
                )
                counts["audit_events"] += cur.rowcount
    return counts

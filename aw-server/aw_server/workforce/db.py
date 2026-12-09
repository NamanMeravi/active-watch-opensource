"""Storage for admins, employees, devices, alerts and the audit log.

Production uses MongoDB (``AW_EMPLOYEE_MONGODB_URI``). Tests set
``app.config["WORKFORCE_DB"]`` to a :class:`MemoryDB`, which implements the
small subset of the pymongo collection API used here (equality filters,
``$set``/``$unset``/``$push`` updates and unique indexes).

Watcher events are NOT stored here: they stay in aw-server's own datastore,
in buckets named ``aw-watcher-<name>_<client_id>``.
"""

import copy
import os
import threading
from typing import Any, Dict, Iterable, List, Optional, Sequence

from flask import current_app

COLLECTIONS = ("admins", "sessions", "employees", "devices", "alerts", "audit")

# (collection, field) pairs that must be unique.
UNIQUE = (
    ("admins", "username"),
    ("sessions", "token_hash"),
    ("employees", "pc_ip"),
    ("devices", "machine_guid"),
    ("devices", "token_hash"),
)


class DuplicateKey(Exception):
    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


class NotConfigured(Exception):
    pass


class StorageError(Exception):
    pass


def _matches(doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
    for key, expected in query.items():
        value = doc.get(key)
        if isinstance(expected, dict) and "$in" in expected:
            if value not in expected["$in"]:
                return False
        elif value != expected:
            return False
    return True


class MemoryCollection:
    def __init__(self, unique: Sequence[str] = ()):
        self._docs: List[Dict[str, Any]] = []
        self._unique = tuple(unique)
        self._lock = threading.Lock()

    def _check_unique(self, doc: Dict[str, Any], ignore: Optional[Dict] = None):
        for field in ("_id",) + self._unique:
            value = doc.get(field)
            if value is None:
                continue
            for other in self._docs:
                if other is not ignore and other.get(field) == value:
                    raise DuplicateKey(field)

    def insert_one(self, doc: Dict[str, Any]):
        with self._lock:
            doc = copy.deepcopy(doc)
            if "_id" not in doc:
                doc["_id"] = os.urandom(12).hex()
            self._check_unique(doc)
            self._docs.append(doc)
            return doc["_id"]

    def find_one(self, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            for doc in self._docs:
                if _matches(doc, query):
                    return copy.deepcopy(doc)
        return None

    def find(self, query: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(d) for d in self._docs if _matches(d, query or {})]

    def update_one(self, query: Dict[str, Any], update: Dict[str, Any]) -> bool:
        with self._lock:
            for doc in self._docs:
                if not _matches(doc, query):
                    continue
                candidate = copy.deepcopy(doc)
                candidate.update(update.get("$set", {}))
                for key in update.get("$unset", {}):
                    candidate.pop(key, None)
                for key, value in update.get("$push", {}).items():
                    candidate.setdefault(key, []).append(value)
                self._check_unique(candidate, ignore=doc)
                doc.clear()
                doc.update(candidate)
                return True
        return False

    def delete_one(self, query: Dict[str, Any]) -> bool:
        with self._lock:
            for i, doc in enumerate(self._docs):
                if _matches(doc, query):
                    del self._docs[i]
                    return True
        return False

    def delete_many(self, query: Dict[str, Any]) -> int:
        with self._lock:
            keep = [d for d in self._docs if not _matches(d, query)]
            removed = len(self._docs) - len(keep)
            self._docs = keep
            return removed

    def count_documents(self, query: Dict[str, Any]) -> int:
        return len(self.find(query))


class MemoryDB:
    def __init__(self):
        unique: Dict[str, List[str]] = {}
        for coll, field in UNIQUE:
            unique.setdefault(coll, []).append(field)
        self._collections = {
            name: MemoryCollection(unique.get(name, ())) for name in COLLECTIONS
        }

    def __getitem__(self, name: str) -> MemoryCollection:
        return self._collections[name]


class MongoCollection:
    """Adapts a pymongo collection to the MemoryCollection interface."""

    def __init__(self, collection):
        self._c = collection

    def _call(self, fn, *args):
        from pymongo.errors import DuplicateKeyError, PyMongoError

        try:
            return fn(*args)
        except DuplicateKeyError as e:
            key = (getattr(e, "details", None) or {}).get("keyValue") or {}
            raise DuplicateKey(next(iter(key), "_id")) from e
        except PyMongoError as e:
            raise StorageError(str(e)) from e

    def insert_one(self, doc):
        return self._call(lambda: self._c.insert_one(dict(doc)).inserted_id)

    def find_one(self, query):
        return self._call(self._c.find_one, query)

    def find(self, query=None):
        return self._call(lambda: list(self._c.find(query or {})))

    def update_one(self, query, update):
        return self._call(lambda: self._c.update_one(query, update).matched_count > 0)

    def delete_one(self, query):
        return self._call(lambda: self._c.delete_one(query).deleted_count > 0)

    def delete_many(self, query):
        return self._call(lambda: self._c.delete_many(query).deleted_count)

    def count_documents(self, query):
        return self._call(self._c.count_documents, query)


class MongoDB:
    def __init__(self, uri: str, database: str):
        from pymongo import MongoClient

        self._client = MongoClient(uri, serverSelectionTimeoutMS=3000)
        self._db = self._client[database]
        self._indexes_ready = False
        self._lock = threading.Lock()

    def _ensure_indexes(self):
        with self._lock:
            if self._indexes_ready:
                return
            from pymongo.errors import PyMongoError

            try:
                for coll, field in UNIQUE:
                    # sparse: devices waiting for a token have no token_hash.
                    self._db[coll].create_index(field, unique=True, sparse=True)
                self._db["sessions"].create_index("expires_at")
            except PyMongoError as e:
                raise StorageError(str(e)) from e
            self._indexes_ready = True

    def __getitem__(self, name: str) -> MongoCollection:
        self._ensure_indexes()
        return MongoCollection(self._db[name])


_db_lock = threading.Lock()


def get_db():
    """Return the workforce database for the current app."""
    app = current_app
    override = app.config.get("WORKFORCE_DB")
    if override is not None:
        return override
    with _db_lock:
        db = app.extensions.get("workforce_db")
        if db is None and os.environ.get("AW_WORKFORCE_DB") == "memory":
            # Development/demo only: nothing survives a restart.
            db = MemoryDB()
            app.extensions["workforce_db"] = db
        if db is None:
            uri = os.environ.get("AW_EMPLOYEE_MONGODB_URI")
            if not uri:
                raise NotConfigured("AW_EMPLOYEE_MONGODB_URI is not set")
            name = os.environ.get("AW_EMPLOYEE_MONGODB_DATABASE", "activitywatch")
            db = MongoDB(uri, name)
            app.extensions["workforce_db"] = db
    return db


def strip_private(doc: Optional[Dict[str, Any]], fields: Iterable[str]) -> Optional[Dict]:
    if doc is None:
        return None
    return {k: v for k, v in doc.items() if k not in set(fields)}

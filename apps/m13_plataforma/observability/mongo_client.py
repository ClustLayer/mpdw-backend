"""Cliente MongoDB ligero con soporte de almacén falso en pruebas."""

from __future__ import annotations

import logging
import os
from typing import Any, Protocol

from django.conf import settings

from apps.m13_plataforma.observability.fake_mongo_store import FakeMongoStore

logger = logging.getLogger(__name__)

_STORE_CACHE: dict[str, MongoStore] = {}


class MongoStore(Protocol):
    def insert_many(self, collection: str, docs: list[dict[str, Any]]) -> None: ...

    def insert_one(self, collection: str, doc: dict[str, Any]) -> None: ...

    def aggregate(
        self, collection: str, pipeline: list[dict[str, Any]], *, max_time_ms: int = 2000
    ) -> list[dict[str, Any]]: ...


class PyMongoStore:
    def __init__(self, uri: str, database: str) -> None:
        from pymongo import MongoClient

        self._db: Any = MongoClient(uri, serverSelectionTimeoutMS=3000)[database]

    def insert_many(self, collection: str, docs: list[dict[str, Any]]) -> None:
        if docs:
            self._db[collection].insert_many(docs, ordered=False)

    def insert_one(self, collection: str, doc: dict[str, Any]) -> None:
        self._db[collection].insert_one(doc)

    def aggregate(
        self, collection: str, pipeline: list[dict[str, Any]], *, max_time_ms: int = 2000
    ) -> list[dict[str, Any]]:
        return list(self._db[collection].aggregate(pipeline, maxTimeMS=max_time_ms))


def _db_name(uri_env: str, default_db: str) -> str:
    from_env = os.environ.get(f"{uri_env}_DB", "").strip()
    if from_env:
        return from_env
    from_settings = getattr(settings, f"{uri_env}_DB", "")
    if isinstance(from_settings, str) and from_settings.strip():
        return from_settings.strip()
    return default_db


def build_store(uri_env: str, *, default_db: str = "mpdw_observability") -> MongoStore | None:
    if getattr(settings, "MPDW_OBSERVABILITY_FAKE_MONGO", False):
        key = f"fake:{uri_env}"
        if key not in _STORE_CACHE:
            _STORE_CACHE[key] = FakeMongoStore()
        return _STORE_CACHE[key]
    uri = os.environ.get(uri_env, "").strip() or getattr(settings, uri_env, "") or ""
    if not uri:
        logger.warning("Mongo no configurado (%s vacío); telemetría desactivada.", uri_env)
        return None
    db_name = _db_name(uri_env, default_db)
    cache_key = f"{uri_env}:{db_name}"
    if cache_key in _STORE_CACHE:
        return _STORE_CACHE[cache_key]
    try:
        store = PyMongoStore(uri, db_name)
    except Exception:  # pragma: no cover
        logger.exception("No se pudo conectar a Mongo (%s).", uri_env)
        return None
    _STORE_CACHE[cache_key] = store
    return store

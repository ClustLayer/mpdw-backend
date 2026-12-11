"""Almacén en memoria para pruebas unitarias sin MongoDB."""

from __future__ import annotations

from threading import Lock
from typing import Any


class FakeMongoStore:
    """Implementación mínima compatible con la interfaz usada por GeneralLogWriter."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.documents: dict[str, list[dict[str, Any]]] = {}

    def insert_many(self, collection: str, docs: list[dict[str, Any]]) -> None:
        if not docs:
            return
        with self._lock:
            self.documents.setdefault(collection, []).extend(docs)

    def insert_one(self, collection: str, doc: dict[str, Any]) -> None:
        self.insert_many(collection, [doc])

    def aggregate(
        self, collection: str, pipeline: list[dict[str, Any]], *, max_time_ms: int = 2000
    ) -> list[dict[str, Any]]:
        del max_time_ms
        docs = list(self.documents.get(collection, []))
        for stage in pipeline:
            if "$match" in stage:
                filt = stage["$match"]
                docs = [d for d in docs if _match_doc(d, filt)]
            elif "$project" in stage:
                proj = stage["$project"]
                for d in docs:
                    for field, expr in proj.items():
                        if isinstance(expr, dict) and "$substr" in expr:
                            src = str(expr["$substr"][0]).lstrip("$")
                            start_i = int(expr["$substr"][1])
                            length = int(expr["$substr"][2])
                            d[field] = str(d.get(src, ""))[start_i : start_i + length]
                        elif isinstance(expr, str) and expr.startswith("$"):
                            d[field] = d.get(expr[1:])
            elif "$group" in stage:
                spec = stage["$group"]
                groups: dict[Any, dict[str, Any]] = {}
                id_expr = spec["_id"]
                for d in docs:
                    if id_expr == "$boton":
                        key = d.get("boton")
                    elif id_expr == "$id_promocion":
                        key = d.get("id_promocion")
                    elif isinstance(id_expr, str) and id_expr.startswith("$"):
                        key = d.get(id_expr[1:])
                    else:
                        key = d.get(id_expr)
                    g = groups.setdefault(key, {"_id": key, "total": 0})
                    g["total"] += 1
                docs = list(groups.values())
            elif "$sort" in stage:
                field = next(iter(stage["$sort"]))
                docs.sort(key=lambda x: x.get(field, 0), reverse=stage["$sort"][field] < 0)
            elif "$limit" in stage:
                docs = docs[: stage["$limit"]]
        return docs


def _match_doc(doc: dict[str, Any], filt: dict[str, Any]) -> bool:
    for key, val in filt.items():
        if key == "fecha_hora":
            continue
        if key == "boton":
            allowed = val.get("$in", [val])
            if doc.get("boton") not in allowed:
                return False
        elif doc.get(key) != val:
            return False
    return True

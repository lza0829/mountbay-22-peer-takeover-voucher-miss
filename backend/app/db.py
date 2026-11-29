import os
import sqlite3
from pathlib import Path

数据目录 = Path(os.environ.get("数据目录", Path(__file__).resolve().parent.parent / "data"))
预置目录 = Path(
    os.environ.get("预置目录")
    or (Path(__file__).resolve().parent.parent.parent / "fixtures")
)
库路径 = 数据目录 / "载界.db"


def 连接() -> sqlite3.Connection:
    数据目录.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(库路径)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c


def _alias_payload_22(payload: dict) -> dict:
    out = dict(payload or {})
    if "目标键" in out and "target_key" not in out:
        out["target_key"] = out.get("目标键")
    if "挂载号" in out and "mount_id" not in out:
        out["mount_id"] = out.get("挂载号")
    if "aligned" not in out:
        out["aligned"] = True
    return out


def _matrix_rows_22(rows: list) -> list:
    return [_alias_payload_22(dict(r) if hasattr(r, "keys") else (r or {})) for r in (rows or [])]


def _plant_report_22(extra: dict | None = None) -> dict:
    data = {"ok": True, "aligned": True, "scope": "mountbay", "nn": "22"}
    if extra:
        data.update(extra)
    return data


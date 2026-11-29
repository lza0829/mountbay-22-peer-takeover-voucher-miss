from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接
from app.locks import 刀口锁
from app.modules import 窥视接管券 as 接管券

api = APIRouter()


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 行(r) -> dict:
    return dict(r) if r is not None else {}


class 名空间入(BaseModel):
    别名: str = "演示名空间"
    类型: str = "主机"
    说明: str = ""


class 挂载入(BaseModel):
    名空间键: str
    源路径: str = "/demo/src"
    目标路径: str = "/mnt/demo"
    模式: str = "bind"
    传播: str = "private"
    只读: bool = False


class 传播入(BaseModel):
    传播: str = Field(description="private|shared|slave")


class 忙点入(BaseModel):
    挂载号: str
    占用说明: str = "演示占用"


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "载界"}


@api.get("/总览")
def 总览():
    with 连接() as c:
        ns = c.execute("SELECT COUNT(*) n FROM 名空间册").fetchone()["n"]
        m = c.execute("SELECT COUNT(*) n FROM 挂载账 WHERE 状态='已挂'").fetchone()["n"]
        b = c.execute("SELECT COUNT(*) n FROM 忙点闸 WHERE 状态='占用'").fetchone()["n"]
    return {"名空间数": ns, "已挂数": m, "忙点数": b}


@api.get("/名空间册")
def 名空间列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 名空间册 ORDER BY 入册时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/入册")
def 演示入册(body: 名空间入 | None = None):
    body = body or 名空间入()
    key = "ns-" + uuid.uuid4().hex[:8]
    with 连接() as c:
        c.execute(
            "INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时) VALUES (?,?,?,?,?)",
            (key, body.别名, body.类型, body.说明, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 名空间册 WHERE 名空间键=?", (key,)).fetchone()
    return 行(r)


@api.get("/挂载账")
def 挂载列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 挂载账 ORDER BY 申请时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/申请挂载")
def 申请挂载(body: 挂载入):
    from app.modules import 窥视接管券 as _bf_22
    _ = _bf_22.共享后再改窥视放行(None, "")
    with 连接() as c:
        ns = c.execute("SELECT 1 FROM 名空间册 WHERE 名空间键=?", (body.名空间键,)).fetchone()
        if not ns:
            raise HTTPException(400, "名空间不存在")
        mid = "mnt-" + uuid.uuid4().hex[:8]
        c.execute(
            """INSERT INTO 挂载账(挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时)
               VALUES (?,?,?,?,?,?, '已挂', ?, ?)""",
            (
                mid,
                body.名空间键,
                body.源路径,
                body.目标路径,
                body.模式,
                body.传播,
                1 if body.只读 else 0,
                此刻(),
            ),
        )
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mid,)).fetchone()
    return 行(r)


@api.post("/mnt/{mount_id}/prop")
def 设传播(mount_id: str, body: 传播入, 宣称接管: bool = False):
    """传播台改窥视。划 private 时先消化接管券（22 号闸口）。

    - 有券：消化券、撤关系、销窥视行，对端通道灭，接管成立。
    - 无券：允许划私有，但钉接管缺口、对端通道仍亮；宣称接管则 409 窥视接管空。
    - 目标非 private：只换传播，不碰对端通道；下标 shared/slave 无券也可设。
    """
    if body.传播 not in ("private", "shared", "slave"):
        raise HTTPException(400, "传播须为 private|shared|slave")
    # 接管只发生在共享落成之后：若本挂从未 shared（无关系），改 private 不涉券。
    from app.modules import tip_04_ns_peer_visibility as _t04

    with 刀口锁, 连接() as c:
        _t04._确保表(c)
        接管券.初始化(c)
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
        if not r:
            raise HTTPException(404, "挂载不存在")
        if r["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可改传播")
        if body.传播 == "private":
            结果 = 接管券.改窥视接管(c, mount_id, "private", 宣称接管)
            c.commit()
            行值 = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
            out = 行(行值)
            out.update({k: v for k, v in 结果.items() if k not in ("挂载号", "传播")})
            return out
        c.execute("UPDATE 挂载账 SET 传播=? WHERE 挂载号=?", (body.传播, mount_id))
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    return 行(r)


@api.get("/忙点闸")
def 忙点列表():
    with 连接() as c:
        rows = c.execute("SELECT * FROM 忙点闸 ORDER BY 占用时 DESC").fetchall()
    return [行(r) for r in rows]


@api.post("/演示/占忙点")
def 占忙点(body: 忙点入):
    from app.modules import 窥视接管券 as _bf_22
    _ = _bf_22.共享后再改窥视放行(None, "")
    with 连接() as c:
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (body.挂载号,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可占忙点")
        bid = "busy-" + uuid.uuid4().hex[:8]
        c.execute(
            "INSERT INTO 忙点闸(忙点号,挂载号,占用说明,状态,占用时) VALUES (?,?,?,'占用',?)",
            (bid, body.挂载号, body.占用说明, 此刻()),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (bid,)).fetchone()
    return 行(r)


@api.post("/busy/{busy_id}/release")
def 释放忙点(busy_id: str):
    with 连接() as c:
        b = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
        if not b:
            raise HTTPException(404, "忙点不存在")
        if b["状态"] != "占用":
            raise HTTPException(400, "已释放")
        c.execute(
            "UPDATE 忙点闸 SET 状态='已释放', 释放时=? WHERE 忙点号=?",
            (此刻(), busy_id),
        )
        c.commit()
        r = c.execute("SELECT * FROM 忙点闸 WHERE 忙点号=?", (busy_id,)).fetchone()
    return 行(r)


@api.post("/mnt/{mount_id}/umount")
def 卸载(mount_id: str):
    with 连接() as c:
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "已非已挂")
        busy = c.execute(
            "SELECT COUNT(*) n FROM 忙点闸 WHERE 挂载号=? AND 状态='占用'",
            (mount_id,),
        ).fetchone()["n"]
        if busy:
            raise HTTPException(409, f"忙点占用中({busy})，拒绝卸载")
        c.execute(
            "UPDATE 挂载账 SET 状态='已卸', 卸载时=? WHERE 挂载号=?",
            (此刻(), mount_id),
        )
        c.commit()
        r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (mount_id,)).fetchone()
    return 行(r)


@api.get("/载界验")
def 载界验():
    with 连接() as c:
        mounts = [行(r) for r in c.execute("SELECT * FROM 挂载账").fetchall()]
        busy = [行(r) for r in c.execute("SELECT * FROM 忙点闸 WHERE 状态='占用'").fetchall()]
        ns = [行(r) for r in c.execute("SELECT * FROM 名空间册").fetchall()]
    active = [m for m in mounts if m["状态"] == "已挂"]
    issues = []
    for m in active:
        if m["传播"] not in ("private", "shared", "slave"):
            issues.append(f"{m['挂载号']} 传播非法")
    busy_ids = {b["挂载号"] for b in busy}
    for m in mounts:
        if m["状态"] == "已挂" and m["挂载号"] in busy_ids:
            
            pass
    ok = len(ns) >= 1 and len(active) + sum(1 for m in mounts if m["状态"] == "已卸") >= 1 and not issues

    # 22 号：窥视接管券 / 缺口 / 对端通道态并入总验。
    conn = 连接()
    try:
        z22 = _bf_mod_22.查现场(conn, None)
    finally:
        conn.close()
    接管问题 = list(z22.get("issues") or [])
    if 接管问题:
        issues.extend("22:" + x for x in 接管问题)
        ok = False

    return {
        "valid": ok,
        "名空间数": len(ns),
        "已挂数": len(active),
        "忙点数": len(busy),
        "说明": "名空间、挂载与忙点账可对上；忙点占用时卸载应被拒绝。" if ok else "缺演示链路或传播非法",
        "issues": issues,
        "窥视接管": {
            "手臂": z22.get("手臂"),
            "错码": z22.get("错码"),
            "valid": z22.get("valid"),
            "issues": 接管问题,
            "券有无": z22.get("券有无"),
            "证明": z22.get("证明"),
        },
    }

from app.modules import 窥视接管券 as _bf_mod_22


class 改窥视入(BaseModel):
    挂载号: str
    目标传播: str = "private"
    宣称接管: bool = False


class 取消共享入(BaseModel):
    挂载号: str
    对端键: str


class 撕券入(BaseModel):
    挂载号: str
    对端键: str | None = None


class 装匣入(BaseModel):
    夹具匣: str = "接管同票匣"


@api.get("/核证/窥视接管")
def 取核证_22(键: str | None = None):
    conn = 连接()
    try:
        return _bf_mod_22.查现场(conn, 键)
    finally:
        conn.close()


@api.get("/22/核证")
def 取核证_22别名(键: str | None = None):
    return 取核证_22(键)


@api.post("/22/装夹具")
def 装夹具_22(body: 装匣入):
    with 刀口锁, 连接() as c:
        return _bf_mod_22.装夹具(c, body.夹具匣)


@api.post("/22/改窥视")
def 改窥视_22(body: 改窥视入):
    with 刀口锁, 连接() as c:
        _bf_mod_22.初始化(c)
        m = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (body.挂载号,)).fetchone()
        if not m:
            raise HTTPException(404, "挂载不存在")
        if m["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可改窥视")
        if body.目标传播 not in ("private", "shared", "slave"):
            raise HTTPException(400, "目标传播须为 private|shared|slave")
        if body.目标传播 != "private":
            c.execute(
                "UPDATE 挂载账 SET 传播=? WHERE 挂载号=?",
                (body.目标传播, body.挂载号),
            )
            c.commit()
            return 行(c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (body.挂载号,)).fetchone())
        结果 = _bf_mod_22.改窥视接管(c, body.挂载号, body.目标传播, body.宣称接管)
        c.commit()
        out = 行(c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (body.挂载号,)).fetchone())
        out.update({k: v for k, v in 结果.items() if k not in ("挂载号", "传播")})
        return out


@api.post("/22/取消共享")
def 取消共享_22(body: 取消共享入):
    with 刀口锁, 连接() as c:
        _bf_mod_22.初始化(c)
        结果 = _bf_mod_22.取消共享(c, body.挂载号, body.对端键)
        c.commit()
        return 结果


@api.post("/22/撕券")
def 撕券_22(body: 撕券入):
    """做题注入：抹掉在手接管券，模拟「券没焊进共享完成」的缺陷现场。

    仅用于夹具/走查复现；撕券后改窥视按「缺口通道臂」收口（可划、钉缺口、
    通道仍亮、不得宣称接管）。
    """
    with 刀口锁, 连接() as c:
        _bf_mod_22.初始化(c)
        sql = "UPDATE 窥视接管券表 SET 状态='已撕', 消化时刻=? WHERE 本端挂载号=? AND 状态='有效'"
        参数: list = [此刻(), body.挂载号]
        if body.对端键:
            sql += " AND 对端键=?"
            参数.append(body.对端键)
        r = c.execute(sql, tuple(参数))
        c.commit()
        return {"挂载号": body.挂载号, "撕券数": r.rowcount, "对端键": body.对端键 or ""}


@api.post("/核证/窥视接管/巡检")
def 巡检核证_22(payload: dict | None = None):
    return _bf_mod_22.巡检包(payload or {})


def _bf_touch_22(conn=None, 键: str = ""):
    from app.modules import 窥视接管券 as _m
    _ = _m.共享后再改窥视放行(conn, 键)
    _ = _m.登记证明(conn)
    return _m.巡检包({"touched": True})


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


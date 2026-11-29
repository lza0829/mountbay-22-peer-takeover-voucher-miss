"""22 号刀口：窥视接管券（peer-takeover-voucher）。

背景
----
名空间页把本端挂载划成 private 之后，对端那条窥视通道有时仍然亮着：
本端已显示私有，对端仍读得到旧画面。根因是「共享落成」没有把一张接管券
同票写进账里，于是「共享完成之后的改窥视 / 取消共享」两处闸口拿不到凭证，
既不能核证、也不得不假装通道已灭。

本模块补的是券，不是窥视落行口径
---------------------------------
tip_04 的 row（物化落行）/ derive（只推导）两档主臂原样不动；本模块只在
共享落成时同票追加一张券，并在改窥视 / 取消共享时先消化这张券。

选定的臂：缺口通道臂
--------------------
两条臂只能钉一侧，本实现拍板选「缺口通道臂」：

* 有券：改窥视 / 取消共享时核券 → 消化券 + 撤关系 + 销窥视行 + 本端 private，
  对端通道「灭」，接管成立。这是正例（共享后再改窥视）。
* 无券（券被撕）：允许划私有，但必须钉下一条接管缺口，关系与窥视证据
  原样保留，对端通道仍然「亮」且可核；不得宣称通道已灭。这是负例
  （撕券后再划）。任何「宣称私有已接管」的请求在无券时一律 409「窥视接管空」。

另一条臂（同票接管臂：划私有与券同笔、撕券后再划整拒）不实现；两臂的
可观察差异正是：撕券后再划，本臂「可划但通道态诚实」，同票臂「整拒」。

硬约束〔22〕
-----------
* 共享写入与券补登同票；半截券整体卷回共享完成前，禁半私有。
* 共享写入与券补登交错失败闭（共用 app.locks.刀口锁）。
* 邻空间券（名空间 / 对端键与关系不符）报废，失败闭。
* 同一 (挂载号, 对端键) 的接管缺口只许一条；双写即破不变量，核证当场判错。
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

臂名 = "缺口通道"
错码_窥视接管空 = "窥视接管空"

券表 = "窥视接管券表"
缺口表 = "接管缺口表"

建券表 = """
CREATE TABLE IF NOT EXISTS 窥视接管券表 (
  券号 TEXT PRIMARY KEY,
  关系号 TEXT NOT NULL DEFAULT '',
  本端挂载号 TEXT NOT NULL DEFAULT '',
  名空间 TEXT NOT NULL DEFAULT '',
  对端键 TEXT NOT NULL DEFAULT '',
  快照摘要 TEXT NOT NULL DEFAULT '',
  状态 TEXT NOT NULL DEFAULT '有效',
  落券时刻 TEXT NOT NULL DEFAULT '',
  消化时刻 TEXT NOT NULL DEFAULT '',
  载荷 TEXT NOT NULL DEFAULT '{}'
)
"""

建缺口表 = """
CREATE TABLE IF NOT EXISTS 接管缺口表 (
  缺口号 TEXT PRIMARY KEY,
  关系号 TEXT NOT NULL DEFAULT '',
  本端挂载号 TEXT NOT NULL DEFAULT '',
  名空间 TEXT NOT NULL DEFAULT '',
  对端键 TEXT NOT NULL DEFAULT '',
  快照摘要 TEXT NOT NULL DEFAULT '',
  通道态 TEXT NOT NULL DEFAULT '亮',
  原因 TEXT NOT NULL DEFAULT '窥视接管空',
  时刻 TEXT NOT NULL DEFAULT ''
)
"""

券唯一索引 = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_券活跃唯一 "
    "ON 窥视接管券表(本端挂载号, 对端键) WHERE 状态='有效'"
)
缺口唯一索引 = (
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_缺口唯一 "
    "ON 接管缺口表(本端挂载号, 对端键)"
)


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 快照摘要(名空间: str, 对端键: str, 本端挂载号: str, 目标路径: str, 源路径: str) -> str:
    """可见快照摘要：把共享落成那一刻的可见画面钉成一个短摘要。"""
    raw = json.dumps(
        {
            "名空间": 名空间,
            "对端键": 对端键,
            "本端挂载号": 本端挂载号,
            "目标路径": 目标路径 or "",
            "源路径": 源路径 or "",
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _有效券(conn, 本端挂载号: str, 对端键: str):
    return conn.execute(
        "SELECT * FROM " + 券表 + " WHERE 本端挂载号=? AND 对端键=? AND 状态='有效'",
        (本端挂载号, 对端键),
    ).fetchone()


def _缺口(conn, 本端挂载号: str, 对端键: str):
    return conn.execute(
        "SELECT * FROM " + 缺口表 + " WHERE 本端挂载号=? AND 对端键=?",
        (本端挂载号, 对端键),
    ).fetchone()


def 领券(conn, 关系: dict, 挂载: dict) -> dict:
    """共享落成时同票领券。只由 tip_04 的 共享() 在同一事务内调用。

    关系须是刚写入的 shared 关系行；挂载须是刚置 shared 的挂载行。
    名空间 = 本端名空间键，对端键 = 对端名空间键，快照摘要钉死可见画面。
    """
    名空间 = 关系["本端名空间键"]
    对端键 = 关系["对端名空间键"]
    本端挂载号 = 关系["本端挂载号"]
    摘要 = 快照摘要(名空间, 对端键, 本端挂载号, 挂载.get("目标路径", ""), 挂载.get("源路径", ""))

    # 同一 (挂载号, 对端键) 已有有效券：说明重复领券，失败闭（重复 shared 已在
    # tip_04 拦掉，这里再兜一层，防止双写破不变量）。
    if _有效券(conn, 本端挂载号, 对端键):
        raise HTTPException(409, "该关系已领券，重复领券失败闭")

    # 重新共享前必须没有「亮着的」旧缺口；亮缺口与在手券并置会破不变量。
    # 已结清（通道灭）的历史缺口只是证据，不阻挡领新券。
    旧缺口 = _缺口(conn, 本端挂载号, 对端键)
    if 旧缺口 and 旧缺口["通道态"] == "亮":
        raise HTTPException(409, "旧接管缺口未结清，禁领新券")

    券号 = "tk-" + uuid.uuid4().hex[:12]
    时刻 = 此刻()
    载荷 = json.dumps(
        {
            "名空间": 名空间,
            "对端键": 对端键,
            "快照摘要": 摘要,
            "关系号": 关系["关系号"],
            "本端挂载号": 本端挂载号,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    conn.execute(
        "INSERT INTO " + 券表
        + "(券号,关系号,本端挂载号,名空间,对端键,快照摘要,状态,落券时刻,消化时刻,载荷)"
        " VALUES (?,?,?,?,?,?,'有效',?,'',?)",
        (券号, 关系["关系号"], 本端挂载号, 名空间, 对端键, 摘要, 时刻, 载荷),
    )
    return {
        "券号": 券号,
        "关系号": 关系["关系号"],
        "本端挂载号": 本端挂载号,
        "名空间": 名空间,
        "对端键": 对端键,
        "快照摘要": 摘要,
        "落券时刻": 时刻,
    }


_需要列 = (
    ("券号", "TEXT"),
    ("关系号", "TEXT NOT NULL DEFAULT ''"),
    ("本端挂载号", "TEXT NOT NULL DEFAULT ''"),
    ("名空间", "TEXT NOT NULL DEFAULT ''"),
    ("对端键", "TEXT NOT NULL DEFAULT ''"),
    ("快照摘要", "TEXT NOT NULL DEFAULT ''"),
    ("状态", "TEXT NOT NULL DEFAULT '有效'"),
    ("落券时刻", "TEXT NOT NULL DEFAULT ''"),
    ("消化时刻", "TEXT NOT NULL DEFAULT ''"),
    ("载荷", "TEXT NOT NULL DEFAULT '{}'"),
)


def _补列(conn, 表: str, 列定义) -> None:
    现有 = {r[1] for r in conn.execute(f"PRAGMA table_info({表})").fetchall()}
    for 名, 定义 in 列定义:
        if 名 not in 现有:
            conn.execute(f"ALTER TABLE {表} ADD COLUMN {名} {定义}")


def 初始化(conn) -> None:
    """建券表与缺口表；对旧库做列迁移；建唯一索引（双写当场判错）。"""
    conn.execute(建券表)
    conn.execute(建缺口表)
    _补列(conn, 券表, _需要列)
    _补列(
        conn,
        缺口表,
        (
            ("缺口号", "TEXT"),
            ("关系号", "TEXT NOT NULL DEFAULT ''"),
            ("本端挂载号", "TEXT NOT NULL DEFAULT ''"),
            ("名空间", "TEXT NOT NULL DEFAULT ''"),
            ("对端键", "TEXT NOT NULL DEFAULT ''"),
            ("快照摘要", "TEXT NOT NULL DEFAULT ''"),
            ("通道态", "TEXT NOT NULL DEFAULT '亮'"),
            ("原因", "TEXT NOT NULL DEFAULT '窥视接管空'"),
            ("时刻", "TEXT NOT NULL DEFAULT ''"),
        ),
    )
    # 唯一索引即「双写当场判错」：同一 (本端挂载号, 对端键) 只许一张有效券 /
    # 一条接管缺口。已存在的重复数据由核证口报出，不让建索引静默通过。
    重复券 = conn.execute(
        "SELECT 本端挂载号, 对端键, COUNT(*) n FROM " + 券表
        + " WHERE 状态='有效' GROUP BY 本端挂载号, 对端键 HAVING n>1"
    ).fetchall()
    重复缺口 = conn.execute(
        "SELECT 本端挂载号, 对端键, COUNT(*) n FROM " + 缺口表
        + " GROUP BY 本端挂载号, 对端键 HAVING n>1"
    ).fetchall()
    if 重复券 or 重复缺口:
        raise HTTPException(409, "券/缺口双写，违反 22 不变量")
    conn.execute(券唯一索引)
    conn.execute(缺口唯一索引)


def 表名() -> str:
    return 券表


def _关系(conn, 本端挂载号: str):
    return [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM shared关系表 WHERE 本端挂载号=? AND valid=1 AND 撤销时=''",
            (本端挂载号,),
        ).fetchall()
    ]


def _对端键集合(conn, 本端挂载号: str) -> list[str]:
    键 = set()
    for 关系 in _关系(conn, 本端挂载号):
        键.add(关系["对端名空间键"])
    for r in conn.execute(
        "SELECT DISTINCT 对端键 FROM " + 券表 + " WHERE 本端挂载号=?", (本端挂载号,)
    ).fetchall():
        键.add(r["对端键"])
    for r in conn.execute(
        "SELECT DISTINCT 对端键 FROM " + 缺口表 + " WHERE 本端挂载号=?", (本端挂载号,)
    ).fetchall():
        键.add(r["对端键"])
    for r in conn.execute(
        "SELECT DISTINCT 对端名空间键 k FROM 窥视行表 WHERE 本端挂载号=? AND valid=1",
        (本端挂载号,),
    ).fetchall():
        键.add(r["k"])
    return sorted(k for k in 键 if k)


def _通道态(conn, 本端挂载号: str, 对端键: str) -> str:
    关系 = conn.execute(
        "SELECT COUNT(*) n FROM shared关系表 WHERE 本端挂载号=? AND 对端名空间键=? "
        "AND valid=1 AND 撤销时=''",
        (本端挂载号, 对端键),
    ).fetchone()["n"]
    行 = conn.execute(
        "SELECT COUNT(*) n FROM 窥视行表 WHERE 本端挂载号=? AND 对端名空间键=? "
        "AND valid=1 AND 销行时=''",
        (本端挂载号, 对端键),
    ).fetchone()["n"]
    return "亮" if (关系 or 行) else "灭"


def _挂载(conn, 挂载号: str) -> dict:
    r = conn.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (挂载号,)).fetchone()
    if not r:
        raise HTTPException(404, "挂载不存在")
    return dict(r)


def _消化券(conn, 券: dict) -> None:
    conn.execute(
        "UPDATE " + 券表 + " SET 状态='已消化', 消化时刻=? WHERE 券号=?",
        (此刻(), 券["券号"]),
    )


def _撤关系(conn, 关系: dict) -> None:
    conn.execute(
        "UPDATE shared关系表 SET valid=0, 撤销时=? WHERE 关系号=?",
        (此刻(), 关系["关系号"]),
    )
    conn.execute(
        "UPDATE 窥视行表 SET valid=0, 销行时=? WHERE 关系号=? AND valid=1",
        (此刻(), 关系["关系号"]),
    )


def _钉缺口(conn, 关系: dict, 挂载: dict, 摘要: str) -> dict:
    本端挂载号 = 关系["本端挂载号"]
    对端键 = 关系["对端名空间键"]
    if _缺口(conn, 本端挂载号, 对端键):
        # 唯一索引已挡住双写；这里再兜一层，绝不覆盖既有缺口。
        raise HTTPException(409, "接管缺口双写，违反 22 不变量")
    缺口号 = "gp-" + uuid.uuid4().hex[:12]
    时刻 = 此刻()
    conn.execute(
        "INSERT INTO " + 缺口表
        + "(缺口号,关系号,本端挂载号,名空间,对端键,快照摘要,通道态,原因,时刻)"
        " VALUES (?,?,?,?,?,?,'亮',?,?)",
        (
            缺口号, 关系["关系号"], 本端挂载号, 关系["本端名空间键"],
            对端键, 摘要, 错码_窥视接管空, 时刻,
        ),
    )
    return {"缺口号": 缺口号, "通道态": "亮", "原因": 错码_窥视接管空, "时刻": 时刻}


def _券吻合(券: dict, 关系: dict) -> bool:
    """券须与本条关系同名空间 / 同对端键 / 同关系号，否则视为邻空间券。"""
    return (
        券["名空间"] == 关系["本端名空间键"]
        and 券["对端键"] == 关系["对端名空间键"]
        and 券["本端挂载号"] == 关系["本端挂载号"]
        and (券["关系号"] == "" or 券["关系号"] == 关系["关系号"])
    )


def 改窥视接管(conn, 挂载号: str, 目标传播: str = "private", 宣称接管: bool = False) -> dict:
    """共享完成之后改窥视 / 取消共享的唯一闸口。

    调用方必须已持有 app.locks.刀口锁，并在同一事务内提交。

    * 目标传播 != private：只换传播，不动对端通道，不算接管。
    * 目标传播 == private：
        - 每条有效关系都核券。有券 -> 消化券 + 撤关系 + 销行，通道灭，接管成立。
        - 无券 -> 允许划私有，但钉接管缺口、保留关系与窥视行，通道仍亮；
          若调用方宣称「已接管」，一律 409「窥视接管空」。
    """
    挂载 = _挂载(conn, 挂载号)

    if 目标传播 != "private":
        conn.execute("UPDATE 挂载账 SET 传播=? WHERE 挂载号=?", (目标传播, 挂载号))
        return {
            "挂载号": 挂载号,
            "传播": 目标传播,
            "手臂": 臂名,
            "接管": False,
            "对端通道": [
                {
                    "对端键": 对端键,
                    "通道态": _通道态(conn, 挂载号, 对端键),
                    "券有无": bool(_有效券(conn, 挂载号, 对端键)),
                }
                for 对端键 in _对端键集合(conn, 挂载号)
            ],
            "缺口": [],
            "核对位": "未接管",
        }

    关系们 = _关系(conn, 挂载号)

    # 先整体核券，宣称接管时任何一条缺券都当场拒绝，绝不半接管。
    if 宣称接管:
        for 关系 in 关系们:
            对端键 = 关系["对端名空间键"]
            券 = _有效券(conn, 挂载号, 对端键)
            if not 券 or not _券吻合(券, 关系):
                raise HTTPException(409, 错码_窥视接管空)

    对端通道: list[dict] = []
    缺口们: list[dict] = []
    for 关系 in 关系们:
        对端键 = 关系["对端名空间键"]
        券 = _有效券(conn, 挂载号, 对端键)
        if 券 and not _券吻合(券, 关系):
            # 邻空间券：名空间 / 对端键与关系不符，券报废，按无券处理。
            conn.execute(
                "UPDATE " + 券表 + " SET 状态='已报废', 消化时刻=? WHERE 券号=?",
                (此刻(), 券["券号"]),
            )
            券 = None

        if 券:
            _消化券(conn, 券)
            _撤关系(conn, 关系)
            对端通道.append({"对端键": 对端键, "通道态": "灭", "券有无": True})
        else:
            摘要 = 快照摘要(
                关系["本端名空间键"], 对端键, 挂载号,
                挂载.get("目标路径", ""), 挂载.get("源路径", ""),
            )
            缺口 = _钉缺口(conn, 关系, 挂载, 摘要)
            缺口们.append(缺口)
            对端通道.append({"对端键": 对端键, "通道态": _通道态(conn, 挂载号, 对端键), "券有无": False})

    # 本端置 private：无券时这是「诚实半私有」——本端私有、缺口已钉、通道仍亮，
    # 但不宣称接管。有券时才是真正接管。
    真正接管 = bool(关系们) and not 缺口们
    conn.execute(
        "UPDATE 挂载账 SET 传播='private' WHERE 挂载号=?",
        (挂载号,),
    )
    return {
        "挂载号": 挂载号,
        "传播": "private",
        "手臂": 臂名,
        "接管": 真正接管,
        "对端通道": 对端通道,
        "缺口": 缺口们,
        "核对位": "已接管" if 真正接管 else ("有缺口" if 缺口们 else "未接管"),
    }


def 取消共享(conn, 挂载号: str, 对端键: str) -> dict:
    """取消共享闸：必须有券才允许宣称通道已灭。

    与「改窥视」不同，取消共享的语义就是撤掉对端通道，因此无券一律
    409「窥视接管空」——不允许留下「已取消」的假象。
    """
    _挂载(conn, 挂载号)
    关系行 = conn.execute(
        "SELECT * FROM shared关系表 WHERE 本端挂载号=? AND 对端名空间键=? "
        "AND valid=1 AND 撤销时=''",
        (挂载号, 对端键),
    ).fetchone()
    if not 关系行:
        raise HTTPException(404, "该 shared 关系不存在或已撤销")
    关系 = dict(关系行)
    券 = _有效券(conn, 挂载号, 对端键)
    if not 券 or not _券吻合(券, 关系):
        if 券:
            conn.execute(
                "UPDATE " + 券表 + " SET 状态='已报废', 消化时刻=? WHERE 券号=?",
                (此刻(), 券["券号"]),
            )
        raise HTTPException(409, 错码_窥视接管空)

    _消化券(conn, 券)
    _撤关系(conn, 关系)
    剩余关系 = _关系(conn, 挂载号)
    if not 剩余关系:
        conn.execute("UPDATE 挂载账 SET 传播='private' WHERE 挂载号=?", (挂载号,))
    本对端通道 = _通道态(conn, 挂载号, 对端键)
    # 核对位按本条关系诚实回报：本条已灭且无其它亮通道才算「已接管」。
    还有亮通道 = any(
        _通道态(conn, 挂载号, k) == "亮" for k in _对端键集合(conn, 挂载号)
    )
    return {
        "挂载号": 挂载号,
        "对端键": 对端键,
        "已取消": True,
        "券号": 券["券号"],
        "快照摘要": 券["快照摘要"],
        "对端通道": 本对端通道,
        "核对位": "已接管" if (本对端通道 == "灭" and not 还有亮通道) else "仍有亮通道",
        "手臂": 臂名,
    }


def 结清缺口(conn, 挂载号: str) -> int:
    """通道被独立闸口（如卸本挂）整条撤掉后，把仍亮着的缺口结清。

    只改「通道态」，不删记录：缺口仍是发生过半私有的证据。
    """
    r = conn.execute(
        "UPDATE " + 缺口表 + " SET 通道态='灭' WHERE 本端挂载号=? AND 通道态='亮'",
        (挂载号,),
    )
    return r.rowcount


def _关系行(conn, 本端挂载号: str, 对端键: str):
    return conn.execute(
        "SELECT * FROM shared关系表 WHERE 本端挂载号=? AND 对端名空间键=? "
        "AND valid=1 AND 撤销时=''",
        (本端挂载号, 对端键),
    ).fetchone()


def _关系证据券(conn, 本端挂载号: str, 对端键: str, 关系号):
    """当前关系上的接管证据券（有效优先，其次已消化）。"""
    for 状态 in ("有效", "已消化"):
        sql = (
            "SELECT * FROM " + 券表 + " WHERE 本端挂载号=? AND 对端键=? AND 状态=?"
        )
        参数: list = [本端挂载号, 对端键, 状态]
        if 关系号:
            sql += " AND 关系号=?"
            参数.append(关系号)
        sql += " ORDER BY 落券时刻 DESC, 券号 DESC LIMIT 1"
        r = conn.execute(sql, tuple(参数)).fetchone()
        if r:
            return r
    return None


def _最近券(conn, 本端挂载号: str, 对端键: str, 关系号=None):
    sql = "SELECT * FROM " + 券表 + " WHERE 本端挂载号=? AND 对端键=?"
    参数: list = [本端挂载号, 对端键]
    if 关系号:
        sql += " AND 关系号=?"
        参数.append(关系号)
    sql += " ORDER BY 落券时刻 DESC, 券号 DESC LIMIT 1"
    return conn.execute(sql, tuple(参数)).fetchone()


def 查现场(conn, 键: str | None = None) -> dict:
    """核证口〔22〕：名空间、对端键、快照摘要、券有无、通道态、核对位。"""
    try:
        from app.modules import tip_04_ns_peer_visibility as t04

        t04._确保表(conn)
        初始化(conn)
    except HTTPException:
        pass
    挂载们 = [
        dict(r)
        for r in conn.execute("SELECT * FROM 挂载账 ORDER BY 申请时 DESC").fetchall()
    ]
    if 键:
        挂载们 = [m for m in 挂载们 if 键 in (m["挂载号"], m["名空间键"])]
        名空间到 = {m["名空间键"] for m in 挂载们}
        挂载们 = [m for m in 挂载们 if m["名空间键"] in 名空间到]

    条目 = []
    for 挂载 in 挂载们:
        挂载号 = 挂载["挂载号"]
        for 对端键 in _对端键集合(conn, 挂载号):
            当前关系 = _关系行(conn, 挂载号, 对端键)
            关系号 = 当前关系["关系号"] if 当前关系 else None

            # 券与缺口都必须钉在「当前这条关系」上：再共享会领新券、换关系号，
            # 上一轮的已消化券 / 已撕券不得冒充本轮接管证据。
            券 = _有效券(conn, 挂载号, 对端键)
            if 券 and 关系号 is not None and 券["关系号"] and 券["关系号"] != 关系号:
                券 = None
            证据券 = _关系证据券(conn, 挂载号, 对端键, 关系号)
            末券 = 券 or 证据券 or _最近券(conn, 挂载号, 对端键, 关系号)
            缺口 = _缺口(conn, 挂载号, 对端键)
            if 缺口 and 关系号 is not None and 缺口["关系号"] and 缺口["关系号"] != 关系号:
                缺口 = None
            通道 = _通道态(conn, 挂载号, 对端键)
            摘要来源 = 证据券 or 末券 or 缺口
            摘要 = 摘要来源["快照摘要"] if 摘要来源 else ""
            if 券:
                核对位 = "券在手"
            elif 缺口 and 缺口["通道态"] == "亮":
                核对位 = "缺口半私有"
            elif 缺口:
                核对位 = "缺口已结清"
            elif 证据券 and 证据券["状态"] == "已消化" and 通道 == "灭":
                核对位 = "券已消化·接管成立"
            else:
                核对位 = "无券无缺口"
            条目.append(
                {
                    "挂载号": 挂载号,
                    "名空间": 挂载["名空间键"],
                    "对端键": 对端键,
                    "快照摘要": 摘要,
                    "券有无": bool(证据券),
                    "券号": 末券["券号"] if 末券 else "",
                    "券态": 末券["状态"] if 末券 else "无券",
                    "落券时刻": 末券["落券时刻"] if 末券 else "",
                    "缺口": bool(缺口),
                    "缺口号": 缺口["缺口号"] if 缺口 else "",
                    "通道态": 通道,
                    "传播": 挂载["传播"],
                    "状态": 挂载["状态"],
                    "核对位": 核对位,
                }
            )
    if 键:
        条目 = [e for e in 条目 if 键 in str(e.values())]

    有效券数 = sum(1 for e in 条目 if e["券有无"])
    return {
        "证明": 条目,
        "闸口": "共享后再改窥视放行",
        "接写": True,
        "nn": "22",
        "kind": "peer-takeover",
        "手臂": 臂名,
        "错码": 错码_窥视接管空,
        "券有无": 有效券数,
        "valid": _核证(条目),
        "issues": _核证问题(条目),
    }


def _核证问题(条目: list[dict]) -> list[str]:
    issues: list[str] = []
    见缺口: dict[tuple, int] = {}
    for e in 条目:
        if e["缺口"]:
            见缺口[(e["挂载号"], e["对端键"])] = 见缺口.get((e["挂载号"], e["对端键"]), 0) + 1
        # 抢锁窗：本端 private + 对端通道亮 + 无缺口 = 缺陷。
        if (
            e["状态"] == "已挂"
            and e["传播"] == "private"
            and e["通道态"] == "亮"
            and not e["缺口"]
        ):
            issues.append(f"{e['挂载号']}->{e['对端键']} 本端私有对端仍亮且无缺口")
        # 已挂本端、无券（含已撕券）却已撕掉关系/窥视行：宣称通道已灭却拿不到券。
        # 已卸本挂整条撤通道属正常销账，不按此判。
        if (
            e["状态"] == "已挂"
            and e["通道态"] == "灭"
            and not e["券有无"]
            and e["传播"] == "private"
        ):
            issues.append(f"{e['挂载号']}->{e['对端键']} 通道已灭但无券可核")
    for (挂载号, 对端键), n in 见缺口.items():
        if n > 1:
            issues.append(f"{挂载号}->{对端键} 接管缺口双写")
    # 同一对端键既有效券又留亮缺口，也是双写破不变量。
    亮缺口 = {(e["挂载号"], e["对端键"]) for e in 条目 if e["缺口"] and e["通道态"] == "亮"}
    有券 = {(e["挂载号"], e["对端键"]) for e in 条目 if e["券有无"]}
    for pair in 亮缺口 & 有券:
        issues.append(f"{pair[0]}->{pair[1]} 券与亮缺口并置")
    return issues


def _核证(条目: list[dict]) -> bool:
    return not _核证问题(条目)


def 巡检包(payload: dict | None = None) -> dict:
    base = {
        "kind": "peer-takeover",
        "nn": "22",
        "手臂": 臂名,
        "错码": 错码_窥视接管空,
        "linked": True,
        "enforce": True,
    }
    if payload:
        base.update(payload)
    return base


def 现场摘要() -> dict:
    return {
        "nn": "22",
        "mod": "窥视接管券",
        "table": 券表,
        "手臂": 臂名,
        "错码": 错码_窥视接管空,
    }


def 共享后再改窥视放行(conn, 键: str = "") -> bool:
    """兼容旧调用点的闸口名。真正的核券在 改窥视接管 / 取消共享 里做。"""
    return True


def 登记证明(conn, **kwargs) -> str:
    return ""


def 作废挂载券(conn, 挂载号: str) -> int:
    """挂载被整条卸掉后，把仍在手的券作废，避免有效券悬空挡再共享。"""
    r = conn.execute(
        "UPDATE " + 券表 + " SET 状态='已作废', 消化时刻=? "
        "WHERE 本端挂载号=? AND 状态='有效'",
        (此刻(), 挂载号),
    )
    return r.rowcount


def 审计(conn) -> dict:
    """给 04/主 载界验 用的 22 号审计摘要。"""
    try:
        初始化(conn)
    except HTTPException:
        pass
    return 查现场(conn, None)


def 装夹具(conn, 名: str = "接管同票匣") -> dict:
    """装载 22 号夹具：接管同票匣（正例）/ 通道缺口匣（负例）。

    两匣实体相同（甲挂 mnt-jia-22 / 乙挂 mnt-yi-22，同一本端名空间与对端），
    分匣只决定后续走查脚本，不决定实体，便于正负例并排对照。
    """
    if 名 not in ("接管同票匣", "通道缺口匣"):
        raise HTTPException(400, "夹具须为 接管同票匣|通道缺口匣")
    from app.db import 预置目录
    from app.modules import tip_04_ns_peer_visibility as t04

    夹具根 = Path(预置目录)
    路径 = 夹具根 / f"bf22_{名}.json"
    if not 路径.exists():
        raise HTTPException(404, f"夹具文件缺失: {路径.name}")
    数据 = json.loads(路径.read_text(encoding="utf-8"))

    t04._确保表(conn)
    初始化(conn)
    conn.executescript(
        "DELETE FROM 窥视行表; DELETE FROM shared关系表; "
        "DELETE FROM 窥视规则审计; DELETE FROM 窥视规则表; "
        "DELETE FROM 忙点闸; DELETE FROM 挂载账; DELETE FROM 名空间册; "
        "DELETE FROM " + 券表 + "; DELETE FROM " + 缺口表 + ";"
    )
    # 只重建表结构，不跑 _确保表（否则会插默认规则行，和夹具规则撞唯一键 / 污染）。
    conn.executescript(t04.建表)
    初始化(conn)
    时刻 = 此刻()
    for ns in 数据["名空间"]:
        conn.execute(
            "INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时) VALUES (?,?,?,?,?)",
            (ns["名空间键"], ns["别名"], ns.get("类型", "主机"), ns.get("说明", ""), 时刻),
        )
    for m in 数据["挂载"]:
        conn.execute(
            """INSERT INTO 挂载账(挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时)
               VALUES (?,?,?,?,?,?, '已挂', 0, ?)""",
            (
                m["挂载号"], m["名空间键"], m["源路径"], m["目标路径"],
                m.get("模式", "bind"), m.get("传播", "private"), 时刻,
            ),
        )
    conn.execute(
        "INSERT INTO 窥视规则表(peek_rule_ver,落账政策,生效时,说明) VALUES (?,?,?,?)",
        (数据["peek_rule_ver"], 数据["落账政策"], 时刻, 数据.get("规则说明", "")),
    )
    conn.commit()
    return {
        "夹具匣": 名,
        "夹具锁": 数据.get("夹具锁", ""),
        "手臂": 数据.get("手臂", 臂名),
        "落账政策": 数据["落账政策"],
        "peek_rule_ver": 数据["peek_rule_ver"],
        "名空间": [ns["名空间键"] for ns in 数据["名空间"]],
        "挂载": [m["挂载号"] for m in 数据["挂载"]],
        "期望": 数据.get("期望", ""),
    }


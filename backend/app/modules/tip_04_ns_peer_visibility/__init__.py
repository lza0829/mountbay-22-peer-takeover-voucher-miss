
"""tip_04 跨名空间窥视（ns-peer-visibility）。

两条落账政策，行为由 ``规则表.peek_rule_ver`` 版本化：

* ``row``  物化（row-plus-one）：shared 成功后在对端账落窥视行（对端行数 +1）；
  本端卸本挂时同票删除窥视行，对端不得残留幽灵可见行。
* ``derive`` 推导（derive-no-row）：对端不落行（行数不变），传播台/载界验按
  shared 关系推导可见清单。

硬约束：
* 窥视行更新与卸本挂串行化，冲突一律失败闭（409），不留半票。
* 窥视行落账与本端 shared 徽章、删窥视行与本端卸本挂，均在同一事务同票提交：
  本端已共享徽章不得单独亮起；对端不得残留幽灵可见行。
* 忙点占用只表示挂载忙，不产生任何窥视证据，禁止冒充可见行。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接
from app.locks import 刀口锁
from app.modules import 窥视接管券 as 接管券

默认规则版本 = "peek-v1-row"
支持政策 = ("row", "derive")

建表 = """
CREATE TABLE IF NOT EXISTS 窥视规则表 (
  peek_rule_ver TEXT PRIMARY KEY,
  落账政策 TEXT NOT NULL CHECK (落账政策 IN ('row','derive')),
  生效时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS shared关系表 (
  关系号 TEXT PRIMARY KEY,
  本端挂载号 TEXT NOT NULL,
  本端名空间键 TEXT NOT NULL,
  对端名空间键 TEXT NOT NULL,
  peek_rule_ver TEXT NOT NULL,
  valid INTEGER NOT NULL DEFAULT 1,
  建立时 TEXT NOT NULL,
  撤销时 TEXT NOT NULL DEFAULT ''
);
-- 仅活跃关系唯一；软删历史行（valid=0）不阻挡后续重新建立。
CREATE UNIQUE INDEX IF NOT EXISTS idx_shared活跃唯一
  ON shared关系表(本端挂载号, 对端名空间键) WHERE valid=1;
CREATE TABLE IF NOT EXISTS 窥视行表 (
  窥视号 TEXT PRIMARY KEY,
  关系号 TEXT NOT NULL,
  本端挂载号 TEXT NOT NULL,
  本端名空间键 TEXT NOT NULL,
  对端名空间键 TEXT NOT NULL,
  目标路径 TEXT NOT NULL,
  源路径 TEXT NOT NULL,
  peek_rule_ver TEXT NOT NULL,
  valid INTEGER NOT NULL DEFAULT 1,
  落账时 TEXT NOT NULL,
  销行时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 窥视规则审计 (
  审计号 TEXT PRIMARY KEY,
  旧版本 TEXT NOT NULL DEFAULT '',
  新版本 TEXT NOT NULL,
  旧政策 TEXT NOT NULL DEFAULT '',
  新政策 TEXT NOT NULL,
  变更时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
"""


def 此刻() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _确保表(c) -> None:
    c.executescript(建表)
    接管券.初始化(c)

    if not c.execute("SELECT 1 FROM 窥视规则表 LIMIT 1").fetchone():
        c.execute(
            "INSERT INTO 窥视规则表(peek_rule_ver,落账政策,生效时,说明) "
            "VALUES (?,?,?,?)",
            (默认规则版本, "row", 此刻(), "初始规则：对端账物化落窥视行"),
        )


def _规则(c) -> dict:
    _确保表(c)
    
    r = c.execute(
        "SELECT * FROM 窥视规则表 ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    return dict(r)


def _取挂载(c, 挂载号: str) -> dict:
    r = c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (挂载号,)).fetchone()
    if not r:
        raise HTTPException(404, "挂载不存在")
    return dict(r)


def _占用忙点数(c, 挂载号: str) -> int:
    return c.execute(
        "SELECT COUNT(*) n FROM 忙点闸 WHERE 挂载号=? AND 状态='占用'",
        (挂载号,),
    ).fetchone()["n"]


def _有效窥视行(c, 挂载号: str | None = None):
    sql = "SELECT * FROM 窥视行表 WHERE valid=1 AND 销行时=''"
    参数: tuple = ()
    if 挂载号 is not None:
        sql += " AND 本端挂载号=?"
        参数 = (挂载号,)
    return [dict(r) for r in c.execute(sql, 参数).fetchall()]


def _有效关系(c, 挂载号: str | None = None, 对端名空间键: str | None = None):
    sql = "SELECT * FROM shared关系表 WHERE valid=1 AND 撤销时=''"
    参数: list = []
    if 挂载号 is not None:
        sql += " AND 本端挂载号=?"
        参数.append(挂载号)
    if 对端名空间键 is not None:
        sql += " AND 对端名空间键=?"
        参数.append(对端名空间键)
    return [dict(r) for r in c.execute(sql, tuple(参数)).fetchall()]


def _推导对端可见(c, 对端名空间键: str, 规则版本: str) -> list[dict]:
    """derive 政策：按有效 shared 关系推导，不在对端账落行。"""
    rows = c.execute(
        """SELECT r.本端挂载号, r.本端名空间键, r.对端名空间键,
                  m.目标路径, m.源路径, ? AS peek_rule_ver, 1 AS valid
           FROM shared关系表 r JOIN 挂载账 m ON r.本端挂载号=m.挂载号
           WHERE r.valid=1 AND r.撤销时='' AND m.状态='已挂'
             AND r.对端名空间键=?""",
        (规则版本, 对端名空间键),
    ).fetchall()
    return [dict(r) for r in rows]



class 共享入(BaseModel):
    挂载号: str
    对端名空间键: str


class 规则入(BaseModel):
    落账政策: str = Field(description="row|derive")
    说明: str = ""


class 夹具入(BaseModel):
    夹具: str = Field(description="row-plus-one|derive-zero")


api = APIRouter()



@api.get("/规则")
def 查规则():
    with 连接() as c:
        return _规则(c)


@api.post("/规则/版本")
def 切规则(body: 规则入):
    if body.落账政策 not in 支持政策:
        raise HTTPException(400, "落账政策须为 row|derive")
    with 刀口锁, 连接() as c:
        _确保表(c)
        旧 = _规则(c)
        if 旧["落账政策"] == body.落账政策:
            return 旧
        
        
        if _有效窥视行(c) or _有效关系(c):
            raise HTTPException(409, "尚存有效窥视证据，禁止切换落账政策；先卸本端清证据")
        新版号 = f"peek-v{uuid.uuid4().hex[:8]}-{body.落账政策}"
        c.execute(
            "INSERT INTO 窥视规则表(peek_rule_ver,落账政策,生效时,说明) VALUES (?,?,?,?)",
            (新版号, body.落账政策, 此刻(), body.说明),
        )
        c.execute(
            """INSERT INTO 窥视规则审计(审计号,旧版本,新版本,旧政策,新政策,变更时,说明)
               VALUES (?,?,?,?,?,?,?)""",
            (
                "aud-" + uuid.uuid4().hex[:8],
                旧["peek_rule_ver"],
                新版号,
                旧["落账政策"],
                body.落账政策,
                此刻(),
                body.说明,
            ),
        )
        c.commit()
        return _规则(c)


@api.get("/规则/审计")
def 规则审计列表():
    with 连接() as c:
        _确保表(c)
        rows = c.execute(
            "SELECT * FROM 窥视规则审计 ORDER BY rowid"
        ).fetchall()
    return [dict(r) for r in rows]



@api.post("/shared")
def 共享(body: 共享入):
    _ = _bf_gate_22(None, "")
    """本端挂载置 shared；同票落对端窥视证据。

    row：同票 INSERT 窥视行（对端账行数 +1）+ 徽章置 shared。
    derive：只置徽章，不落行（对端账行数不变）。
    """
    with 刀口锁, 连接() as c:
        _确保表(c)
        m = _取挂载(c, body.挂载号)
        if m["状态"] != "已挂":
            raise HTTPException(400, "仅已挂可共享")
        if m["名空间键"] == body.对端名空间键:
            raise HTTPException(400, "对端须为异名空间")
        对端 = c.execute(
            "SELECT 1 FROM 名空间册 WHERE 名空间键=?",
            (body.对端名空间键,),
        ).fetchone()
        if not 对端:
            raise HTTPException(404, "对端名空间不存在")
        规则 = _规则(c)

        
        
        重复 = c.execute(
            "SELECT 1 FROM shared关系表 WHERE 本端挂载号=? AND 对端名空间键=? "
            "AND valid=1 AND 撤销时=''",
            (body.挂载号, body.对端名空间键),
        ).fetchone()
        if 重复:
            raise HTTPException(409, "该 shared 窥视关系已存在，重复申请失败闭")

        
        关系号 = "rel-" + uuid.uuid4().hex[:8]
        c.execute(
            """INSERT INTO shared关系表(关系号,本端挂载号,本端名空间键,对端名空间键,
                 peek_rule_ver,valid,建立时)
               VALUES (?,?,?,?,?,1,?)""",
            (
                关系号, m["挂载号"], m["名空间键"], body.对端名空间键,
                规则["peek_rule_ver"], 此刻(),
            ),
        )
        
        if 规则["落账政策"] == "row":
            窥视号 = "peek-" + uuid.uuid4().hex[:8]
            c.execute(
                """INSERT INTO 窥视行表(窥视号,关系号,本端挂载号,本端名空间键,对端名空间键,
                     目标路径,源路径,peek_rule_ver,valid,落账时)
                   VALUES (?,?,?,?,?,?,?,?,1,?)""",
                (
                    窥视号, 关系号,
                    m["挂载号"], m["名空间键"], body.对端名空间键,
                    m["目标路径"], m["源路径"],
                    规则["peek_rule_ver"], 此刻(),
                ),
            )
        
        c.execute(
            "UPDATE 挂载账 SET 传播='shared' WHERE 挂载号=?",
            (body.挂载号,),
        )
        # 硬约束 22「共享落成须同票写下名空间、对端键、可见快照摘要、落券时刻」：
        # 券与关系 / 窥视行 / 徽章在同一事务内，失败整体卷回，禁半私有。
        券 = 接管券.领券(
            c,
            {
                "关系号": 关系号,
                "本端挂载号": m["挂载号"],
                "本端名空间键": m["名空间键"],
                "对端名空间键": body.对端名空间键,
            },
            m,
        )
        c.commit()
        return {
            "挂载号": body.挂载号,
            "传播": "shared",
            "落账政策": 规则["落账政策"],
            "peek_rule_ver": 规则["peek_rule_ver"],
            "对端名空间键": body.对端名空间键,
            "对端账落行": 1 if 规则["落账政策"] == "row" else 0,
            "接管券": 券,
        }



@api.post("/mnt/{mount_id}/umount")
def 卸本挂(mount_id: str):
    """本端卸本挂：与窥视行销行同票提交，禁幽灵可见行。"""
    挂载号 = mount_id  
    with 刀口锁, 连接() as c:
        _确保表(c)
        m = _取挂载(c, 挂载号)
        if m["状态"] != "已挂":
            raise HTTPException(400, "已非已挂")
        忙 = _占用忙点数(c, 挂载号)
        if 忙:
            
            raise HTTPException(409, f"忙点占用中({忙})，拒绝卸载")
        
        c.execute(
            "UPDATE 窥视行表 SET valid=0, 销行时=? "
            "WHERE 本端挂载号=? AND valid=1 AND 销行时=''",
            (此刻(), 挂载号),
        )
        c.execute(
            "UPDATE shared关系表 SET valid=0, 撤销时=? "
            "WHERE 本端挂载号=? AND valid=1 AND 撤销时=''",
            (此刻(), 挂载号),
        )
        c.execute(
            "UPDATE 挂载账 SET 状态='已卸', 卸载时=?, 传播='private' WHERE 挂载号=?",
            (此刻(), 挂载号),
        )
        # 卸本挂已整条撤掉对端通道：在手的券作废（防悬空挡再共享），
        # 亮着的接管缺口结清通道态（记录保留作为半私有证据）。
        接管券.作废挂载券(c, 挂载号)
        接管券.结清缺口(c, 挂载号)
        c.commit()
        残留行 = c.execute(
            "SELECT COUNT(*) n FROM 窥视行表 WHERE 本端挂载号=? AND valid=1",
            (挂载号,),
        ).fetchone()["n"]
        残留关系 = c.execute(
            "SELECT COUNT(*) n FROM shared关系表 WHERE 本端挂载号=? AND valid=1",
            (挂载号,),
        ).fetchone()["n"]
        if 残留行 or 残留关系:
            
            raise HTTPException(500, "窥视证据残留，事务失败闭")
        return dict(c.execute("SELECT * FROM 挂载账 WHERE 挂载号=?", (挂载号,)).fetchone())



@api.get("/传播台")
def 窥视传播台(名空间键: str | None = None):
    """传播台清单：物化行与推导关系按当前规则给可见清单。"""
    with 连接() as c:
        _确保表(c)
        规则 = _规则(c)
        if 规则["落账政策"] == "row":
            清单 = _有效窥视行(c)
        else:
            名空间 = [
                dict(r)["名空间键"]
                for r in c.execute("SELECT 名空间键 FROM 名空间册").fetchall()
            ]
            清单: list[dict] = []
            for 键 in 名空间:
                清单.extend(_推导对端可见(c, 键, 规则["peek_rule_ver"]))
        if 名空间键 is not None:
            清单 = [
                r
                for r in 清单
                if r.get("对端名空间键") == 名空间键
                or r.get("本端名空间键") == 名空间键
            ]
        return {
            "peek_rule_ver": 规则["peek_rule_ver"],
            "落账政策": 规则["落账政策"],
            "清单": 清单,
        }


@api.get("/对端账")
def 对端账(名空间键: str):
    """对端挂载账：按名空间键过滤；默认隐藏忙点列（忙点不冒充窥视证据）。"""
    with 连接() as c:
        _确保表(c)
        存在 = c.execute(
            "SELECT 1 FROM 名空间册 WHERE 名空间键=?", (名空间键,)
        ).fetchone()
        if not 存在:
            raise HTTPException(404, "名空间不存在")
        规则 = _规则(c)
        
        物化行 = [
            dict(r)
            for r in c.execute(
                "SELECT * FROM 窥视行表 WHERE 对端名空间键=? AND valid=1 AND 销行时=''",
                (名空间键,),
            ).fetchall()
        ]
        if 规则["落账政策"] == "row":
            窥视 = 物化行
            推导行: list[dict] = []
        else:
            
            窥视 = []
            推导行 = _推导对端可见(c, 名空间键, 规则["peek_rule_ver"])
        
        露列 = (
            "本端挂载号",
            "本端名空间键",
            "对端名空间键",
            "目标路径",
            "源路径",
            "peek_rule_ver",
            "valid",
        )
        return {
            "名空间键": 名空间键,
            "落账政策": 规则["落账政策"],
            "peek_rule_ver": 规则["peek_rule_ver"],
            
            "行数": len(物化行),
            
            "推导可见数": len(推导行),
            "含忙点列": False,
            "行": [{k: r.get(k) for k in 露列} for r in (窥视 or 推导行)],
        }


@api.get("/窥视行")
def 窥视行列表(挂载号: str | None = None):
    """窥视行表直查（仅 row 政策有物化行；derive 恒为空）。"""
    with 连接() as c:
        _确保表(c)
        return _有效窥视行(c, 挂载号)



@api.get("/载界验")
def 刀口载界验():
    """收本端挂载号、对端可见清单、是否落行、valid 与 peek_rule_ver 同票核对。"""
    with 连接() as c:
        _确保表(c)
        规则 = _规则(c)
        政策 = 规则["落账政策"]
        issues: list[str] = []

        有效行 = _有效窥视行(c)
        有效关系 = _有效关系(c)
        已挂shared = [
            dict(r)
            for r in c.execute(
                "SELECT * FROM 挂载账 WHERE 传播='shared' AND 状态='已挂'"
            ).fetchall()
        ]
        关系挂载 = {r["本端挂载号"] for r in 有效关系}
        徽章挂载 = {m["挂载号"] for m in 已挂shared}

        
        if 关系挂载 - 徽章挂载:
            issues.append("shared 关系无本端徽章（假可见）")
        if 徽章挂载 - 关系挂载:
            issues.append("shared 徽章无关系凭证（徽章单独亮起）")

        
        幽灵关系 = c.execute(
            """SELECT COUNT(*) n FROM shared关系表 r JOIN 挂载账 m
               ON r.本端挂载号=m.挂载号
               WHERE r.valid=1 AND m.状态='已卸'"""
        ).fetchone()["n"]
        if 幽灵关系:
            issues.append(f"幽灵 shared 关系 {幽灵关系} 条")

        if 政策 == "row":
            
            行挂载 = {r["本端挂载号"] for r in 有效行}
            if 行挂载 != 关系挂载:
                issues.append("物化窥视行与 shared 关系不对齐")
            幽灵行 = c.execute(
                """SELECT COUNT(*) n FROM 窥视行表 p JOIN 挂载账 m
                   ON p.本端挂载号=m.挂载号
                   WHERE p.valid=1 AND m.状态='已卸'"""
            ).fetchone()["n"]
            if 幽灵行:
                issues.append(f"幽灵可见行 {幽灵行} 条")
            
            旧版 = [r for r in 有效行 if r["peek_rule_ver"] != 规则["peek_rule_ver"]]
            if 旧版:
                issues.append("窥视行 peek_rule_ver 与现行规则不一致")
        else:
            
            if 有效行:
                issues.append("derive 政策下出现物化窥视行")

        
        忙占 = c.execute(
            "SELECT COUNT(*) n FROM 忙点闸 WHERE 状态='占用'"
        ).fetchone()["n"]

        
        名空间 = [
            dict(r)["名空间键"]
            for r in c.execute("SELECT 名空间键 FROM 名空间册").fetchall()
        ]
        对端清单: dict[str, int] = {}
        for 键 in 名空间:
            if 政策 == "row":
                n = c.execute(
                    "SELECT COUNT(*) n FROM 窥视行表 WHERE 对端名空间键=? "
                    "AND valid=1 AND 销行时=''",
                    (键,),
                ).fetchone()["n"]
            else:
                n = len(_推导对端可见(c, 键, 规则["peek_rule_ver"]))
            对端清单[键] = n

        valid = not issues
        return {
            "valid": valid,
            "刀口": "04-ns-peer-visibility",
            "夹具锁": "peer-view-row",
            "peek_rule_ver": 规则["peek_rule_ver"],
            "落账政策": 政策,
            "本端挂载号": sorted(关系挂载 | 徽章挂载),
            "物化落行数": len(有效行),
            "有效关系数": len(有效关系),
            "shared已挂数": len(已挂shared),
            "忙点占用数": 忙占,
            "对端可见清单": 对端清单,
            "issues": issues,
        }



预置根 = Path(__file__).resolve().parents[4] / "fixtures" / "04-ns-peer-visibility"


@api.post("/演示/夹具")
def 装夹具(body: 夹具入):
    """从 fixtures/04-ns-peer-visibility 装载预置场景（两名空间 + 本端挂载）。"""
    if body.夹具 not in ("row-plus-one", "derive-zero"):
        raise HTTPException(400, "夹具须为 row-plus-one|derive-zero")
    路径 = 预置根 / f"{body.夹具}.json"
    if not 路径.exists():
        raise HTTPException(404, f"夹具文件缺失: {路径.name}")
    with 刀口锁, 连接() as c:
        _确保表(c)
        data = json.loads(路径.read_text(encoding="utf-8"))
        
        c.executescript(
            "DELETE FROM 窥视行表; DELETE FROM shared关系表; "
            "DELETE FROM 窥视规则审计; DELETE FROM 窥视规则表; "
            "DELETE FROM 忙点闸; DELETE FROM 挂载账; DELETE FROM 名空间册;"
        )
        c.executescript(建表)
        for ns in data["名空间"]:
            c.execute(
                "INSERT INTO 名空间册(名空间键,别名,类型,说明,入册时) VALUES (?,?,?,?,?)",
                (ns["名空间键"], ns["别名"], ns.get("类型", "主机"), ns.get("说明", ""), 此刻()),
            )
        for m in data["挂载"]:
            c.execute(
                """INSERT INTO 挂载账(挂载号,名空间键,源路径,目标路径,模式,传播,状态,只读,申请时)
                   VALUES (?,?,?,?,?,?, '已挂', 0, ?)""",
                (
                    m["挂载号"], m["名空间键"], m["源路径"], m["目标路径"],
                    m.get("模式", "bind"), m.get("传播", "private"), 此刻(),
                ),
            )
        c.execute(
            "INSERT INTO 窥视规则表(peek_rule_ver,落账政策,生效时,说明) VALUES (?,?,?,?)",
            (
                data["peek_rule_ver"],
                data["落账政策"],
                此刻(),
                data.get("规则说明", ""),
            ),
        )
        c.commit()
        return {
            "夹具": body.夹具,
            "夹具锁": data["夹具锁"],
            "peek_rule_ver": data["peek_rule_ver"],
            "落账政策": data["落账政策"],
            "名空间": [ns["名空间键"] for ns in data["名空间"]],
            "挂载": [m["挂载号"] for m in data["挂载"]],
        }


def _bf_gate_22(conn=None, 键: str = ""):
    from app.modules import 窥视接管券 as _proof
    ok = _proof.共享后再改窥视放行(conn, 键)
    _ = _proof.登记证明(conn)
    return ok


def _bf_report_22(extra: dict | None = None) -> dict:
    from app.modules import 窥视接管券 as _proof
    data = _proof.巡检包({"scope": "mountbay", "nn": "22"})
    if extra:
        data.update(extra)
    return data


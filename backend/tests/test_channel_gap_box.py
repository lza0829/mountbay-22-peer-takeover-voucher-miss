
"""通道缺口匣（负例）：撕券后再划，按选定「缺口通道臂」收口。

本臂：允许划私有，但必须钉接管缺口、保持对端通道可核，无券不得宣称通道已灭。
另一臂（同票接管臂）会整拒，本文件断言的是缺口通道臂的可观察差异。
本文件只走「通道缺口匣」，期望常量与 test_takeover_voucher_box.py 互不可见。
"""
from conftest import (
    甲挂,
    乙挂,
    乙端,
    共享,
    取条,
    取消共享,
    核证,
    改窥视,
    撕券,
    装匣,
)

匣 = "通道缺口匣"


def test_撕券后再划_宣称接管整拒空券(client22):
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    assert 撕券(c, 甲挂).json()["撕券数"] == 1

    # 宣称已接管：无券必须 409 窥视接管空，且不改传播。
    r = 改窥视(c, 甲挂, 宣称接管=True)
    assert r.status_code == 409
    assert "窥视接管空" in r.text
    assert [m for m in c.get("/挂载账").json() if m["挂载号"] == 甲挂][0]["传播"] == "shared"


def test_撕券后再划_诚实半私有钉缺口通道仍亮(client22):
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    撕券(c, 甲挂)

    r = 改窥视(c, 甲挂, 宣称接管=False)
    assert r.status_code == 200, r.text
    body = r.json()
    # 允许划私有，但不宣称接管
    assert body["传播"] == "private"
    assert body["接管"] is False
    assert body["核对位"] == "有缺口"
    assert body["缺口"] and body["缺口"][0]["原因"] == "窥视接管空"
    assert body["对端通道"] == [{"对端键": 乙端, "通道态": "亮", "券有无": False}]

    # 核证：缺口已钉、通道仍亮、券无，对端账仍读得到旧画面。
    z = 核证(c)
    条 = 取条(z, 甲挂)
    assert 条["缺口"] is True
    assert 条["通道态"] == "亮"
    assert 条["券有无"] is False
    assert 条["券态"] == "已撕"
    assert 条["传播"] == "private"
    assert z["valid"] is True, z["issues"]
    assert c.get(f"/04/对端账?名空间键={乙端}").json()["行数"] == 1


def test_撕券后取消共享_空券整拒(client22):
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    撕券(c, 甲挂)
    r = 取消共享(c, 甲挂)
    assert r.status_code == 409
    assert "窥视接管空" in r.text
    # 关系原样保留，通道仍亮
    条 = 取条(核证(c), 甲挂)
    assert 条["通道态"] == "亮"


def test_双写缺口当场判错(client22):
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    撕券(c, 甲挂)
    assert 改窥视(c, 甲挂, 宣称接管=False).status_code == 200
    # 同一 (挂载, 对端) 再想钉第二条缺口：唯一索引 / 闸口判错，绝不覆盖。
    r = 改窥视(c, 甲挂, 宣称接管=False)
    assert r.status_code == 409
    assert "双写" in r.text


def test_有券路径与无券路径并排可区分(client22):
    """同一匣内：甲挂凭券接管（通道灭），乙挂撕券半私有（通道亮），并排区分。"""
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    共享(c, 乙挂, 对端="ns-jia-22")
    撕券(c, 乙挂)

    assert 改窥视(c, 甲挂, 宣称接管=True).status_code == 200
    assert 改窥视(c, 乙挂, 宣称接管=False).status_code == 200

    z = 核证(c)
    甲 = 取条(z, 甲挂)
    乙 = 取条(z, 乙挂)
    # 有券：灭 + 已接管
    assert 甲["通道态"] == "灭"
    assert 甲["核对位"] == "券已消化·接管成立"
    assert 甲["券有无"] is True
    # 无券：亮 + 缺口
    assert 乙["通道态"] == "亮"
    assert 乙["核对位"] == "缺口半私有"
    assert 乙["券有无"] is False
    assert 甲["通道态"] != 乙["通道态"]
    assert z["valid"] is True, z["issues"]


def test_撤挂结清缺口不残留亮通道(client22):
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    撕券(c, 甲挂)
    改窥视(c, 甲挂, 宣称接管=False)
    # 卸本挂整条撤通道：缺口结清、券作废、对端无残留。
    assert c.post(f"/04/mnt/{甲挂}/umount").status_code == 200
    z = 核证(c)
    条 = 取条(z, 甲挂)
    assert 条["通道态"] == "灭"
    assert 条["状态"] == "已卸"
    assert z["valid"] is True, z["issues"]
    assert c.get(f"/04/对端账?名空间键={乙端}").json()["行数"] == 0

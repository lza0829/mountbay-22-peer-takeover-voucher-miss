
"""接管同票匣（正例）：共享落成必须同票领券；共享后再改窥视必须核到券。

本文件只走「接管同票匣」。负例（撕券后再划）在 test_channel_gap_box.py，
两匣期望常量互不可见、禁止共用。
"""
from conftest import (
    甲挂,
    甲端,
    乙挂,
    乙端,
    共享,
    取条,
    取消共享,
    核证,
    改窥视,
    装匣,
)

匣 = "接管同票匣"


def test_共享落成同票领券(client22):
    c = client22
    装匣(c, 匣)
    assert 核证(c)["证明"] == []
    r = 共享(c, 甲挂)
    assert r.status_code == 200, r.text
    券 = r.json()["接管券"]
    # 同票写下：名空间、对端键、可见快照摘要、落券时刻
    assert 券["名空间"] == "ns-jia-22"
    assert 券["对端键"] == 乙端
    assert 券["快照摘要"]
    assert 券["落券时刻"]

    条 = 取条(核证(c), 甲挂)
    assert 条["券有无"] is True
    assert 条["券态"] == "有效"
    assert 条["通道态"] == "亮"  # 还没改窥视
    assert 条["传播"] == "shared"
    assert 条["快照摘要"] == 券["快照摘要"]


def test_共享后再改窥视必须核到券且接管成立(client22):
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    r = 改窥视(c, 甲挂, 宣称接管=True)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["接管"] is True
    assert body["传播"] == "private"
    assert body["核对位"] == "已接管"
    assert body["缺口"] == []
    assert body["对端通道"] == [{"对端键": 乙端, "通道态": "灭", "券有无": True}]

    条 = 取条(核证(c), 甲挂)
    assert 条["券态"] == "已消化"  # 券被消化，成为接管证据
    assert 条["券有无"] is True
    assert 条["通道态"] == "灭"
    assert 条["传播"] == "private"
    assert 核证(c)["valid"] is True, 核证(c)["issues"]
    # 对端账不残留可见行（row 政策）
    assert c.get(f"/04/对端账?名空间键={乙端}").json()["行数"] == 0


def test_取消共享须有券否则空(client22):
    c = client22
    装匣(c, 匣)
    共享(c, 甲挂)
    r = 取消共享(c, 甲挂)
    assert r.status_code == 200, r.text
    assert r.json()["已取消"] is True
    assert r.json()["对端通道"] == "灭"
    assert r.json()["快照摘要"]

    条 = 取条(核证(c), 甲挂)
    assert 条["通道态"] == "灭"
    assert 条["券态"] == "已消化"
    assert 核证(c)["valid"] is True, 核证(c)["issues"]

    # 关系已撤：再取消找不到关系
    assert 取消共享(c, 甲挂).status_code == 404


def test_再次共享领新券禁复用旧号(client22):
    c = client22
    装匣(c, 匣)
    v1 = 共享(c, 甲挂).json()["接管券"]["券号"]
    取消共享(c, 甲挂)
    r = 共享(c, 甲挂)
    assert r.status_code == 200, r.text
    v2 = r.json()["接管券"]["券号"]
    assert v2 != v1
    # 核证只认当前关系上的新券
    条 = 取条(核证(c), 甲挂)
    assert 条["券号"] == v2
    assert 条["券态"] == "有效"


def test_甲挂乙挂摘要钉死且互不串(client22):
    c = client22
    装匣(c, 匣)
    # 甲挂共享到乙端；乙挂是另一名空间的挂载，不共享
    a = 共享(c, 甲挂).json()["接管券"]
    z = 核证(c)
    甲 = 取条(z, 甲挂)
    assert 乙挂 not in [e["挂载号"] for e in z["证明"]]
    assert 甲["快照摘要"] == a["快照摘要"]
    assert 甲["对端键"] == 乙端

    # 乙挂共享到甲端，摘要不同，甲乙各自钉死
    b = 共享(c, 乙挂, 对端=甲端).json()["接管券"]
    乙 = 取条(核证(c), 乙挂)
    assert 乙["快照摘要"] == b["快照摘要"]
    assert 乙["对端键"] == 甲端
    assert 甲["快照摘要"] != 乙["快照摘要"]


def test_抢锁窗失败闭_解锁后本端接管道诚实(client22):
    """抢锁窗：共享 + 改窥视交错，任何中间态要么有券可核，要么钉缺口，不得假灭。"""
    import threading

    c = client22
    装匣(c, 匣)
    证书架: list[str] = []
    错误: list[str] = []

    def 共享线():
        try:
            证书架.append(共享(c, 甲挂).json()["接管券"]["券号"])
        except Exception as e:  # noqa: BLE001
            错误.append(str(e))

    def 改窥视线():
        try:
            r = 改窥视(c, 甲挂, 宣称接管=False)
            assert r.status_code == 200, r.text
        except Exception as e:  # noqa: BLE001
            错误.append(str(e))

    t1 = threading.Thread(target=共享线)
    t2 = threading.Thread(target=改窥视线)
    t1.start(); t2.start(); t1.join(); t2.join()
    assert not 错误, 错误

    # 终态：共享成则必有券（有效或已消化）；通道灭必须有券可核，否则必须留亮缺口。
    z = 核证(c)
    assert z["valid"] is True, z["issues"]
    for e in z["证明"]:
        if e["通道态"] == "灭" and e["传播"] == "private" and e["状态"] == "已挂":
            assert e["券有无"] is True
        if e["传播"] == "private" and e["通道态"] == "亮":
            assert e["缺口"] is True


def test_半截券卷回共享完成前_禁半私有(client22):
    """领券失败时，共享必须整体卷回：无徽章、无关系、无窥视行、无半私有无券。"""
    装匣(client22, 匣)
    from app import db
    from app.modules import 窥视接管券 as 券

    # 直接在库里预置一条「亮着的旧缺口」（关系尚不存在），逼领券失败。
    conn = db.连接()
    try:
        券.初始化(conn)
        conn.execute(
            "INSERT INTO 接管缺口表(缺口号,关系号,本端挂载号,名空间,对端键,"
            "快照摘要,通道态,原因,时刻) VALUES (?,?,?,?,?,?,'亮','窥视接管空','t')",
            ("gp-注入", "", 甲挂, "ns-jia-22", 乙端, "seed"),
        )
        conn.commit()
    finally:
        conn.close()

    r = 共享(client22, 甲挂)
    assert r.status_code == 409, r.text

    # 卷回：徽章仍 private、无关系、无窥视行、无在手券。
    m = [x for x in client22.get("/挂载账").json() if x["挂载号"] == 甲挂][0]
    assert m["传播"] == "private"
    assert client22.get("/04/窥视行").json() == []
    v = client22.get("/04/载界验").json()
    assert v["shared已挂数"] == 0
    assert v["有效关系数"] == 0
    conn = db.连接()
    try:
        券.初始化(conn)
        assert conn.execute("SELECT COUNT(*) n FROM 窥视接管券表").fetchone()["n"] == 0
    finally:
        conn.close()


def test_共享写入与券补登交错失败闭(client22):
    """共享（写关系+券）与改窥视/取消共享高并发交错：只许整票成败，禁半票。"""
    import threading

    c = client22
    装匣(c, 匣)
    错误: list[str] = []

    def 共享线(n):
        try:
            for _ in range(n):
                共享(c, 甲挂)
        except Exception as e:  # noqa: BLE001
            错误.append(str(e))

    def 改窥视线(n):
        try:
            for _ in range(n):
                改窥视(c, 甲挂, 宣称接管=False)
        except Exception as e:  # noqa: BLE001
            错误.append(str(e))

    def 取消线(n):
        try:
            for _ in range(n):
                取消共享(c, 甲挂)
        except Exception as e:  # noqa: BLE001
            错误.append(str(e))

    ts = [
        threading.Thread(target=共享线, args=(15,)),
        threading.Thread(target=改窥视线, args=(15,)),
        threading.Thread(target=取消线, args=(15,)),
    ]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not 错误, 错误

    z = 核证(c)
    assert z["valid"] is True, z["issues"]
    # 不变量：已挂 private + 通道亮 必须有缺口；通道灭必须有券可核。
    for e in z["证明"]:
        if e["状态"] != "已挂":
            continue
        if e["通道态"] == "亮" and e["传播"] == "private":
            assert e["缺口"] is True, e
        if e["通道态"] == "灭" and e["传播"] == "private":
            assert e["券有无"] is True, e

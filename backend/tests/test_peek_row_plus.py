
"""物化政策（row-plus-one）测试。

本文件的行数期望只服务 row 政策；derive 政策的期望在 test_peek_derive_zero.py
里另行声明，两档常量禁止共用、禁止互引。
"""
import threading

from conftest import 装载, 共享

夹具名 = "row-plus-one"
本端 = "ns-local-04"
对端 = "ns-peer-04"
挂载 = "mnt-local-04"


期望_shared前对端行数 = 0
期望_shared后对端行数 = 1          
期望_卸后对端行数 = 0
期望_shared后物化窥视行数 = 1
期望_卸后物化窥视行数 = 0


def _对端账(c):
    r = c.get(f"/04/对端账?名空间键={对端}")
    assert r.status_code == 200, r.text
    return r.json()


def test_夹具锁与规则版本(client):
    头 = 装载(client, 夹具名)
    assert 头["夹具锁"] == "peer-view-row"
    assert 头["落账政策"] == "row"
    规则 = client.get("/04/规则").json()
    assert 规则["peek_rule_ver"] == "peek-v1-row"
    assert 规则["落账政策"] == "row"


def test_shared成功后对端行数加一(client):
    装载(client, 夹具名)
    assert _对端账(client)["行数"] == 期望_shared前对端行数
    r = 共享(client, 挂载, 对端)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["对端账落行"] == 1
    assert body["peek_rule_ver"] == "peek-v1-row"

    账 = _对端账(client)
    
    assert 账["行数"] == 期望_shared后对端行数
    assert len(client.get("/04/窥视行").json()) == 期望_shared后物化窥视行数
    行 = 账["行"][0]
    assert 行["本端挂载号"] == 挂载
    assert 行["对端名空间键"] == 对端
    assert 行["valid"] == 1
    assert 行["peek_rule_ver"] == "peek-v1-row"


def test_徽章与窥视行同票亮起(client):
    """禁本端假徽章：shared 成功前无徽章无行；成功后两者同票都在。"""
    装载(client, 夹具名)
    m = [x for x in client.get("/挂载账").json() if x["挂载号"] == 挂载][0]
    assert m["传播"] == "private"
    assert client.get("/04/窥视行").json() == []

    assert 共享(client, 挂载, 对端).status_code == 200
    m = [x for x in client.get("/挂载账").json() if x["挂载号"] == 挂载][0]
    assert m["传播"] == "shared"
    assert len(client.get("/04/窥视行").json()) == 1


def test_卸本挂同票删行禁幽灵(client):
    装载(client, 夹具名)
    共享(client, 挂载, 对端)
    r = client.post(f"/04/mnt/{挂载}/umount")
    assert r.status_code == 200, r.text
    assert r.json()["状态"] == "已卸"

    
    assert _对端账(client)["行数"] == 期望_卸后对端行数
    assert len(client.get("/04/窥视行").json()) == 期望_卸后物化窥视行数
    v = client.get("/04/载界验").json()
    assert v["valid"] is True, v["issues"]
    assert v["物化落行数"] == 0


def test_忙点占用不冒充窥视证据(client):
    装载(client, 夹具名)
    b = client.post("/演示/占忙点", json={"挂载号": 挂载}).json()
    
    assert 共享(client, 挂载, 对端).status_code == 200
    assert _对端账(client)["行数"] == 期望_shared后对端行数
    
    账 = _对端账(client)
    assert 账["含忙点列"] is False
    assert all("忙点" not in k for k in 账["行"][0])

    
    r = client.post(f"/04/mnt/{挂载}/umount")
    assert r.status_code == 409
    assert _对端账(client)["行数"] == 期望_shared后对端行数
    m = [x for x in client.get("/挂载账").json() if x["挂载号"] == 挂载][0]
    assert m["状态"] == "已挂"

    client.post(f"/busy/{b['忙点号']}/release")
    assert client.post(f"/04/mnt/{挂载}/umount").status_code == 200
    assert _对端账(client)["行数"] == 期望_卸后对端行数


def test_重复shared失败闭(client):
    装载(client, 夹具名)
    assert 共享(client, 挂载, 对端).status_code == 200
    r = 共享(client, 挂载, 对端)
    assert r.status_code == 409
    
    assert _对端账(client)["行数"] == 期望_shared后对端行数


def test_同名空间不得共享(client):
    装载(client, 夹具名)
    r = 共享(client, 挂载, 本端)
    assert r.status_code == 400
    assert _对端账(client)["行数"] == 期望_shared前对端行数


def test_载界验收口(client):
    装载(client, 夹具名)
    共享(client, 挂载, 对端)
    v = client.get("/04/载界验").json()
    assert v["valid"] is True
    assert v["夹具锁"] == "peer-view-row"
    assert v["peek_rule_ver"] == "peek-v1-row"
    assert v["落账政策"] == "row"
    assert v["对端可见清单"][对端] == 期望_shared后对端行数
    台 = client.get(f"/04/传播台?名空间键={对端}").json()
    assert 台["peek_rule_ver"] == "peek-v1-row"
    assert len(台["清单"]) == 1


def test_规则版本变更写审计(client):
    装载(client, 夹具名)
    
    r = client.post("/04/规则/版本", json={"落账政策": "derive", "说明": "转推导"})
    assert r.status_code == 200, r.text
    assert r.json()["落账政策"] == "derive"
    审计 = client.get("/04/规则/审计").json()
    assert len(审计) == 1
    assert 审计[0]["旧版本"] == "peek-v1-row"
    assert 审计[0]["新政策"] == "derive"


def test_有窥视行时禁热切换政策(client):
    装载(client, 夹具名)
    共享(client, 挂载, 对端)
    r = client.post("/04/规则/版本", json={"落账政策": "derive"})
    assert r.status_code == 409
    
    assert client.get("/04/规则").json()["落账政策"] == "row"


def test_窥视落行与卸本挂交错压测(client):
    """窥视落行（shared）与卸本挂高并发交错：只允许整票成败，禁半票/幽灵。

    压测必须进仓库：单线程顺序测试覆盖不到交错窗口。
    """
    装载(client, 夹具名)
    轮数 = 30
    错误: list[Exception] = []

    def 落线():
        try:
            for _ in range(轮数):
                共享(client, 挂载, 对端)
        except Exception as e:  
            错误.append(e)

    def 卸线():
        try:
            for _ in range(轮数):
                client.post(f"/04/mnt/{挂载}/umount")
        except Exception as e:  
            错误.append(e)

    t1 = threading.Thread(target=落线)
    t2 = threading.Thread(target=卸线)
    t1.start(); t2.start()
    t1.join(); t2.join()
    assert not 错误, 错误

    
    行表 = client.get("/04/窥视行").json()
    m = [x for x in client.get("/挂载账").json() if x["挂载号"] == 挂载][0]
    if m["状态"] == "已挂" and m["传播"] == "shared":
        assert len(行表) == 1
        assert _对端账(client)["行数"] == 1
    else:
        assert m["状态"] == "已卸"
        assert 行表 == []
        assert _对端账(client)["行数"] == 0
    v = client.get("/04/载界验").json()
    assert v["valid"] is True, v["issues"]

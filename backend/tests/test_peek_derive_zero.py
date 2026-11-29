
"""推导政策（derive-no-row）测试。

行数期望在本文件另行声明，与 test_peek_row_plus.py 的常量物理隔离：
两套落法必须可由行数探针区分，禁止共用期望常量。
"""
from conftest import 装载, 共享

夹具名 = "derive-zero"
本端 = "ns-local-04"
对端 = "ns-peer-04"
挂载 = "mnt-local-04"


期望_shared前对端行数 = 0
期望_shared后对端行数 = 0          
期望_卸后对端行数 = 0
期望_shared后物化窥视行数 = 0      
期望_shared后推演示数 = 1


def _对端账(c):
    r = c.get(f"/04/对端账?名空间键={对端}")
    assert r.status_code == 200, r.text
    return r.json()


def test_夹具锁与规则版本(client):
    头 = 装载(client, 夹具名)
    assert 头["夹具锁"] == "peer-view-row"
    assert 头["落账政策"] == "derive"
    规则 = client.get("/04/规则").json()
    assert 规则["peek_rule_ver"] == "peek-v1-derive"
    assert 规则["落账政策"] == "derive"


def test_shared成功后行数不变只推导(client):
    装载(client, 夹具名)
    assert _对端账(client)["行数"] == 期望_shared前对端行数
    r = 共享(client, 挂载, 对端)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["对端账落行"] == 0
    assert body["peek_rule_ver"] == "peek-v1-derive"

    账 = _对端账(client)
    
    assert 账["行数"] == 期望_shared后对端行数
    
    assert client.get("/04/窥视行").json() == []
    
    assert 账["推导可见数"] == 期望_shared后推演示数
    assert len(账["行"]) == 期望_shared后推演示数
    assert 账["行"][0]["本端挂载号"] == 挂载
    assert 账["行"][0]["valid"] == 1
    台 = client.get(f"/04/传播台?名空间键={对端}").json()
    assert len(台["清单"]) == 期望_shared后推演示数
    assert 台["清单"][0]["对端名空间键"] == 对端


def test_徽章亮起但不落物化行(client):
    装载(client, 夹具名)
    assert 共享(client, 挂载, 对端).status_code == 200
    m = [x for x in client.get("/挂载账").json() if x["挂载号"] == 挂载][0]
    assert m["传播"] == "shared"
    assert client.get("/04/窥视行").json() == []
    v = client.get("/04/载界验").json()
    assert v["valid"] is True
    assert v["物化落行数"] == 0
    assert v["shared已挂数"] == 1


def test_卸后推导清单撤回无幽灵(client):
    装载(client, 夹具名)
    共享(client, 挂载, 对端)
    assert client.post(f"/04/mnt/{挂载}/umount").status_code == 200
    assert _对端账(client)["行数"] == 期望_卸后对端行数
    assert _对端账(client)["行"] == []
    台 = client.get(f"/04/传播台?名空间键={对端}").json()
    assert 台["清单"] == []
    v = client.get("/04/载界验").json()
    assert v["valid"] is True, v["issues"]


def test_忙点不产生推导外证据(client):
    装载(client, 夹具名)
    client.post("/演示/占忙点", json={"挂载号": 挂载})
    assert 共享(client, 挂载, 对端).status_code == 200
    账 = _对端账(client)
    assert 账["行数"] == 期望_shared后对端行数
    assert 账["含忙点列"] is False
    
    assert client.post(f"/04/mnt/{挂载}/umount").status_code == 409
    assert _对端账(client)["推导可见数"] == 期望_shared后推演示数


def test_重复shared推导不重复(client):
    装载(client, 夹具名)
    assert 共享(client, 挂载, 对端).status_code == 200
    
    assert 共享(client, 挂载, 对端).status_code == 409
    assert _对端账(client)["推导可见数"] == 期望_shared后推演示数


def test_规则审计与禁热切换(client):
    装载(client, 夹具名)
    r = client.post("/04/规则/版本", json={"落账政策": "row", "说明": "转物化"})
    assert r.status_code == 200
    assert r.json()["落账政策"] == "row"
    审计 = client.get("/04/规则/审计").json()
    assert 审计[0]["旧版本"] == "peek-v1-derive"
    assert 审计[0]["新政策"] == "row"

    
    client.post("/04/规则/版本", json={"落账政策": "derive"})
    共享(client, 挂载, 对端)
    r = client.post("/04/规则/版本", json={"落账政策": "row"})
    assert r.status_code == 409

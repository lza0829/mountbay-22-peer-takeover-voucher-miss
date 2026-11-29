
"""04 刀口测试公共夹具：每例一个临时库，与 data-live 隔离。

注意：行数期望常量不在此处共享——row-plus-one 与 derive-zero 两档
必须各自声明、互不可见，防止一套常量被两套落法复用。
"""
import pytest
from fastapi.testclient import TestClient

from app import db


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "载界.db")
    from app.main import app

    with TestClient(app) as c:
        yield c


def 装载(c, 夹具名: str) -> dict:
    r = c.post("/04/演示/夹具", json={"夹具": 夹具名})
    assert r.status_code == 200, r.text
    return r.json()


def 共享(c, 挂载号: str, 对端: str):
    return c.post("/04/shared", json={"挂载号": 挂载号, "对端名空间键": 对端})


# ==== 22 号刀口夹具（窥视接管券）====


@pytest.fixture
def client22(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "载界.db")
    from app.main import app
    from app import seed

    with TestClient(app) as c:
        seed.初始化库()
        yield c


甲挂 = "mnt-jia-22"
乙挂 = "mnt-yi-22"
甲端 = "ns-jia-22"
乙端 = "ns-yi-22"


def 装匣(c, 匣: str) -> dict:
    r = c.post("/22/装夹具", json={"夹具匣": 匣})
    assert r.status_code == 200, r.text
    return r.json()


def 共享(c, 挂载号: str, 对端: str = 乙端):
    return c.post("/04/shared", json={"挂载号": 挂载号, "对端名空间键": 对端})


def 改窥视(c, 挂载号: str, 宣称接管: bool = False):
    return c.post(
        "/22/改窥视",
        json={"挂载号": 挂载号, "目标传播": "private", "宣称接管": 宣称接管},
    )


def 取消共享(c, 挂载号: str, 对端: str = 乙端):
    return c.post("/22/取消共享", json={"挂载号": 挂载号, "对端键": 对端})


def 撕券(c, 挂载号: str):
    return c.post("/22/撕券", json={"挂载号": 挂载号})


def 核证(c):
    r = c.get("/22/核证")
    assert r.status_code == 200, r.text
    return r.json()


def 取条(现场: dict, 挂载号: str) -> dict:
    for e in 现场["证明"]:
        if e["挂载号"] == 挂载号:
            return e
    raise AssertionError(f"核证现场缺 {挂载号}")

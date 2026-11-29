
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

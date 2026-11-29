"""进程内串行化闸：共享写入、券补登、改窥视、取消共享共用同一把锁。

22 号刀口要求「共享写入与券补登交错失败闭」「抢锁窗本端私有对端仍亮且无缺口=缺陷」，
所以入口必须共用同一把可重入锁，不能各模块各拿一把。
"""
from __future__ import annotations

import threading

刀口锁 = threading.RLock()

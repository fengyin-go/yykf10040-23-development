"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

release 工作流路由必须排在通用资源路由之前：/api/release/board 等固定子路径
不能被 /api/{module}/{entry_id}（entry_id 为 int）抢先匹配。
"""
from __future__ import annotations

from app.routers import release, resource

ROUTERS = [release, resource]

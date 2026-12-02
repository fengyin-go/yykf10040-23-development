# 施工作业日志台

施工员、监理和项目经理协同填报每日作业日志、核对工序验收、追踪材料进场与设备调度。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 作业日志 | `daily_log` | 日志 | 施工日期、施工部位、作业内容 |
| 材料进场 | `material_in` | 材料进场 | 材料名称、规格型号、进场数量 |
| 设备调度 | `equipment` | 设备 | 设备名称、设备型号、调度时间 |
| 工序验收 | `inspection` | 工序验收 | 工序名称、验收日期、验收结果 |
| 安全检查 | `safety` | 安全检查 | 检查日期、检查部位、隐患描述 |
| 班组登记 | `worker` | 班组 | 班组名称、值班日期、出勤人数 |
| 砼浇筑记录 | `concrete` | 砼浇筑 | 浇筑部位、浇筑方量、配合比编号 |
| 钢筋验收 | `rebar` | 钢筋验收 | 验收部位、规格等级、绑扎间距 |
| 放行办理 | `release` | 钢筋浇筑放行回执 | 回执编号、施工段、钢筋编号、有效期、回执状态 |
| 模板拆除 | `formwork` | 模板拆除 | 拆除部位、浇筑日期、养护天数 |
| 检测报告 | `test_report` | 检测报告 | 报告编号、检测项目、检测结果 |
| 变更签证 | `change_order` | 变更签证 | 变更内容、变更原因、工程量增减 |
| 气象观测 | `weather_log` | 气象观测 | 观测时间、温度读数、风速等级 |
| 余料退场 | `material_out` | 余料退场 | 材料名称、退场数量、退场原因 |
| 节点计划 | `milestone` | 节点计划 | 节点名称、计划日期、实际日期 |
| 现场影像 | `photo_log` | 现场影像 | 拍摄日期、拍摄部位、影像描述 |
| 分包管理 | `subcontractor` | 分包管理 | 分包单位、承包范围、进场日期 |
| 工器具领用 | `tooling` | 工器具 | 工具名称、规格型号、领用数量 |
| 止水节点 | `water_stop` | 止水节点 | 节点部位、止水材料、施工日期 |
| 整改记录 | `rectify` | 整改记录 | 整改事项、责任班组、整改期限 |
| 竣工移交 | `completion` | 竣工移交 | 移交项目、移交日期、接收单位 |

## 钢筋浇筑放行闭环（`release` 放行办理）

钢筋验收与砼浇筑原本只能各自确认，新增的「放行办理」把两者按**同一施工段**串成
可持久查证的闭环：监理签发一份可找回的**钢筋浇筑放行回执**（原放行号 + 有效期），
浇筑员开工确认时交出回执；现场断网先浇的首盘，可在下一班凭双方签认补录核销。

- 页面：前端导航「放行办理」(`/release`，`frontend/src/views/ReleaseView.vue`)，
  砼浇筑行内有「凭回执开工 / 首盘补录」，钢筋验收页对已确认记录提供「签发放行回执」
  深链，并在顶部同步首盘实办待办。
- 领域逻辑：`backend/app/services/release.py`（`ReleaseService`），
  接口：`backend/app/routers/release.py`；回执与核销证据仍落在统一的
  SQLite 模块仓（`modules` 表 `release` 行），跨 `release/concrete/rebar`
  的核销在 `store.edit_many(...)` 同一事务内原子提交。
- 接口：
  - `GET /api/release/board`：新放行办理 / 历史补件 / 钢筋同步待办看板；
  - `POST /api/release/issue`（或通用 `POST /api/release`）：凭同段「已确认」
    钢筋验收签发回执，支持扁平或 `{values:{...}}` 载荷；
  - `POST /api/release/start`：开工确认交出回执，在线核销；
  - `POST /api/release/backfill`：断网首盘下一班补录。
- 关键规则（全部在服务层强制）：
  1. 回执只能来自**相同施工段**且「已确认」的钢筋记录；G120 的回执不能在 G12 核销
     （施工段按精确相等判定，`G12` 不会匹配 `G120`）。
  2. 补录必须有真实实际入模时点 + 监理、浇筑员双方签认 + 签认部位 + 原放行号，
     且首盘时点落在原回执有效期内；只有旧回执或只填一个过去日期不能证明开工。
  3. 证据成立时，即使原钢筋记录（如 R10）此后已被退回，补录仍核销**实际用过的
     原回执/R10**，永久保存首盘时点与原编号；R10 转入「历史补件」并同步钢筋待办，
     状态不被翻案；未开工的回执留在「新放行办理」并给出阻断原因，须等 R11 有效后
     重新签发。
  4. 同一笔首盘补录重复提交幂等，只记一次；同一浇筑不得再以 R11 等其他回执重复核销；
     一张回执只能核销一笔浇筑。
- 种子数据（`app/seed.py`）内置可直接走查的场景基线：G12 的 R10（已确认）/R11
  （待确认）、G120 的 R120（已确认），回执 `FX-G12-R10-01`（对应已双方签认的
  CONC-G12-01 首盘）、`FX-G12-R10-02`（对应只有回执、从未入模的 CONC-G12-02）、
  `FX-G120-R120-01`。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

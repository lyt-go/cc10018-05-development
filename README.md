# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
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
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`，用于承载各模块业务逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 赤潮解除核验

赤潮处置不能仅凭一次观测解除，`backend/app/services/relief.py` 承载解除核验工作流，
路由见 `backend/app/routers/relief.py`（前缀 `/api/red-tide-relief`），前端工作台为
`frontend/src/views/ReliefView.vue`（导航「赤潮解除核验」）。

业务规则：

- 解除须凭**同一海域、两个不同日期**的低藻密度合格观测（限值见 `LOW_DENSITY_LIMIT`）；
  同一观测日期重复提交只计一次，缺一个日期则受理被拦截、赤潮继续保留处置。
- 值班员提交「解除核验」时同步登记复采安排，自动关联为调查航次里可领取的复采项
  （航次编号 `RT-RELIEF-<赤潮id>`）。
- 已确认出航的复采与安全任务，不会因未受理的解除动作被撤掉；受理后只在复采项上
  补写安排处置结果，安全任务原样保留。
- 受理/不予受理都生成不可变处理回执并固化当时的观测依据；事后补录或迟到更正只
  追加观测记录，旧回执不被回改。每个赤潮记录同一时点只有一个生效回执（指针字段
  `生效回执编号`），历史回执全部留痕。
- 赤潮记录的「确认消散」动作增加闸门：没有生效的受理解除回执时拒绝直接消散。
- 航次确认页 `GET /api/red-tide-relief/voyages/{航次id}/confirmation` 供调查员核对
  每个复采项「继续进行/终止复采」、材料是否可办理解除，以及已生效的处理回执。

主要接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/red-tide-relief/cases/{rt_id}` | 赤潮解除案卷（观测、请求、回执、复采安排） |
| POST | `/api/red-tide-relief/cases/{rt_id}/observations` | 录入复采观测（同海域、日期、藻密度） |
| POST | `/api/red-tide-relief/cases/{rt_id}/observations/{obs_id}/correction` | 迟到报告更正（追加记录，不改旧回执） |
| POST | `/api/red-tide-relief/cases/{rt_id}/requests` | 值班员提交复采安排/解除核验请求 |
| POST | `/api/red-tide-relief/requests/{请求编号}/review` | 受理/不予受理，生成处理回执 |
| GET | `/api/red-tide-relief/voyages/{voyage_id}/confirmation` | 航次确认页任务详情 |

对应测试：`backend/tests/test_relief.py`。

# 幕隙 · 巡演布景换场缓冲编排

给巡演舞台监督一份按 cue 排序、分配换景秒数并留有签发依据的运行单。线性分位数回归提供 P50 和 P90 换景时长，监督按现场窗口和演出预算签发。

## 使用场景

虚拟客户折柳剧组有一名舞台监督、两名换景组长和五名舞台工作人员，三个月轮换 5 个小型场地。组长提交合排实测，现有表格取同一平均值，忽略组员人数和布景移动距离。发生音效停顿的测次也会和普通换景混在一起。场地方改 cue 或缩短演出间隔后，纸质旧单容易流回侧幕工作区。

上游由剧组提供演出场地、布景换序、各段技术停顿及合排计时。幕隙组织换景计划和签发变更记录。下游舞台监督、侧幕组长通过运行单确认呼叫顺序、分配秒数和余量。

| 角色 | 权限 | 演示账号与密码 |
|---|---|---|
| 舞台监督 `admin` | 录入、复核、签发、重开演出和查看审计 | `admin` / `admin-hexin-demo` |
| 换景组长 `operator` | 录入计时、编排 cue、请求估算、申请变更单段秒数 | `operator` / `operator-hexin-demo` |
| 侧幕工作人员 `viewer` | 查演出单、估算和已签发运行单 | `viewer` / `viewer-hexin-demo` |

## 一天的演出准备

1. 09:00 查演出 `RIVER-26`，确认江堤小剧场的换景总预算为 270 秒。
2. 09:12 组长录入 `江堤合排_换景实测.tsv#11`，实测到下一幕 58 秒，其中包含 7 秒技术停顿。
3. 10:00 请求 worker 按黑盒剧场实测拟合 P50 和 P90，取回每段换景估算和留出误差。
4. 10:20 夜车段 `CUE-04` 调到首位，之前的缓冲方案因版本冲突无法签发。
5. 10:30 场地方试排只留 40 秒，重新估算后的方案明确显示总预算不足。恢复 270 秒后重新估算。
6. 11:00 组长确认夜车段移道通畅，按该段 P50 申请间隔并留下原因。
7. 11:15 监督签发并锁定 cue 序。侧幕在运行单中检查顺序、各段窗口和剩余预算。
8. 12:10 如主办方改变流程，监督重开演出，旧单标为已替换并保留签发内容，然后签发新版。

## 启动

需要 Docker 和 Compose。在本目录执行：

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:18362/health
```

网关 `http://127.0.0.1:18362`、FastAPI `http://127.0.0.1:19362`、PostgreSQL `127.0.0.1:17862`。接口描述位于 `/openapi.json`。服务包含 Nginx 网关、FastAPI 服务、Python 异步 worker、PostgreSQL 16 和 Redis 7。PostgreSQL 持久化领域状态和任务，Redis 提供 worker 心跳。使用 `docker compose down` 停止服务并保留卷。

```sh
curl -fsS -X POST http://127.0.0.1:18362/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"operator","password":"operator-hexin-demo"}'
```

获得 `access_token` 后在受保护请求传入 `Authorization: Bearer <token>`。以下路径的成功响应均为 JSON。

| 操作 | 接口 |
|---|---|
| 查场地版本及 cue 顺序 | `GET /performances/RIVER-26`、`GET /performances/RIVER-26/cues` |
| 录入计时、查各类场地的计时覆盖 | `POST /changeover-samples`、`GET /changeover-samples/coverage` |
| 重新编排或修改场地预算 | `PATCH /performances/RIVER-26/cues/order`、`PATCH /performances/RIVER-26/setup` |
| 按版本提交估算 | `POST /performances/RIVER-26/buffers`，请求体为 `{"revision":1}`，通过 `GET /jobs/{id}` 取回 `result.plan_id` |
| 查预算与调整单个 cue | `GET /buffers/{plan_id}`、`PATCH /buffers/{plan_id}/allocations/{cue_code}` |
| 签发、读取及重开 | `POST /buffers/{plan_id}/publish`、`GET /buffers/{plan_id}/running-sheet`、`POST /performances/RIVER-26/reopen` |
| 开试换场、查看清单 | `POST /trial-sessions`、`GET /trial-sessions`、`GET /trial-sessions/{session_id}` |
| 领取、退回与提交试换实测 | `POST /trial-sessions/{session_id}/bookings`、`.../bookings/{booking_id}/cancel`、`.../bookings/{booking_id}/practice` |

本地调试可从 `backend/` 用 Python 3.11 虚拟环境安装 `requirements.txt`，从宿主机设置 `DATABASE_URL` 和 `JWT_SECRET`，并提供可访问的 `REDIS_URL`。在同目录启动 `uvicorn main:app` 和 `python -m core.queue_worker` 时使用同一组环境变量。Compose 读取 `GATEWAY_PORT`、`BACKEND_PORT`、`DB_PORT`、`DB_PASSWORD`、`JWT_SECRET`、`SEED_DEMO` 和三个 `DEMO_*_PASSWORD` 变量。

## 试换预约口径

剧场为几台戏预留试换名额，开一场试换会把所选演出的每段 cue 按“布景片数、换景组人数、单向移行米数、技术停顿秒数”登记为一个走法，并用同类场地计时异步拟合 P50/P90。

- 同一四要素的计时少于 6 条时该走法估不出，估算结果为空并带原因；清单把估不出的走法排在最前，其余按 P90 与 P50 的差从大到小排，差值相同再按演出和 cue 稳定排序。
- 同日同剧场，四要素完全相同的走法共用一个预约（`shared_group`），只占一个名额。名额按未结束的预约分组计数，满额时领取请求直接退回，不写入任何占位。
- 两台戏同时提交时，领取事务先锁试换场行，各自取本戏清单最前的未约走法；同一走法的并发领取由部分唯一索引兜底。对同一台戏的重试返回原预约，不会重复占位。
- 只有未练习的预约可以取消并释放名额；提交试换实测后，该预约及共用同一预约的其他演出都视为练完该走法，无需再约。新计时写入后，所有仍未约的走法用最新计时重新估算并重新排序，已约和已练完的走法保持不变。
- 试换实测复用 `changeover_samples` 的计时口径（总时长必须大于技术停顿），因此同一条时间线既喂运行单的分位数模型，也驱动试换清单重排。

## 估算口径

- 输入来自同类场地，最近最多 400 条计时，字段包括布景片数、换景组人数、单向移行米数、技术停顿秒数及人均片数。总计时包含技术停顿。
- 按时间顺序留出最后约五分之一的排练日。训练前提为 30 条、5 日以上，切分后需有 24 条训练记录和 6 条留出记录。查询越过训练数据所见的工作量范围时，任务带原因失败。
- 两个 scikit-learn 线性模型的目标函数为平均 pinball loss 加 L1 惩罚。诊断值包括相同留出集上的 pinball loss 与实测覆盖率。
- 预测向上取整，P50 至少比技术停顿多 1 秒，P90 至少等于 P50。初始分配 P90，降配需说明且不能低于 P50。监督签发前，逐段检查场地方窗口并核对换景总预算。
- 随机种子固定的演示库有 144 条排练计时。相同输入与历史数据按固定查询顺序构成摘要，保存在方案和签发单中。实际巡演需要按场地复测后再采用估算。

## 目录

`backend/domain/` 提供演出编排、实测归档、建模估算、预算复核、签发和试换预约模块。领域 SQL 位于 `backend/migrations/`（试换表见 `040_trial_changeovers.sql`），HTTP 网关配置位于 `gateway/`。场地枚举在 `domain/show_inputs.py` 与 `010_performances.sql`、`020_changeover_samples.sql` 定义，演出状态在 `domain/show_inputs.py` 和 `010_performances.sql`，缓冲单状态在 `domain/plan_inputs.py` 与 `030_buffer_plans.sql`。许可为 MIT，见 [LICENSE](LICENSE)。

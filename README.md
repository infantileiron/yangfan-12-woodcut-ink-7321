# 松螺版房·木刻墨层转印复核

把不同纸面的试印读数统一成相对历史分位，为印版补墨与批次隔离提供依据。

## 业务背景

松螺版房印前组 · 9 人，小批量制作双纸种木刻版画

印工在同一印版上按纸面试印，抄写光密度和纸重。负责人按纸种在旧试印册找相似读数，临开印时才复盘墨层偏移。

- 竹纸和棉纸吸墨水平不同，同一光密度读数不能用相同的硬阈值。
- 光密度仪的离散刻度会让大量样张并列，直接顺序编号造成分位偏差。
- 轻微补墨偏差会拖动整批位置，逐张找极端样张难以发现。

- 上游输入为接收试印光密度和转印后单位面积墨层增重，按纸面及试印批录入。
- 下游交付为领印员拿到纸面批次漂移和补测样张清单，据此先复测再择机开印。

## 算法与数据口径

**纸面内经验分位数变换与留出批次漂移**

仅对基准片建立每纸种、每指标的排序表，按（小于读数的数量 + 0.5×等于读数的数量）/ 样本量映射到 [0,1]，相同读数取并列秩；超出基准取 0 或 1。当用户设定的单侧尾部比例细过基准并列秩粒度（1/(2×基准张数)）时，有效阈值抬到该粒度，保证 30 张小基准册在 1% 尾部下最低档样片仍进入复测，而不是误入常规抽检。待查片两指标均衡比较，任何单项进入两侧极端则复测；单批复测名单至多为「批内张数 − 1」，不铺满整批，同刻度并列按样本编号稳定截断，被截样片回到常规抽检并升级整批处置，因此 6 张挤在同一刻度时该批仍给出确定结论。批次漂移以该批两维分位中位数相对于独立留出片中位数的最大绝对变化为口径，同时给出各指标 KS 距离作为描述量（纯标准库实现，无 scipy 运行期依赖）。单批偏移阈值固定为 20 个百分点，单张尾部阈值由用户设定。每个待查批给出三态结论：**准予开印**、**复测后开印**（有复测样片或出现被截断尾部片）、**批次隔离复测**（漂移越限或复测铺满整批）。

计算单按「数据版本 + 尾部比例」派生 SHA-256 幂等键并落数据库唯一索引：两名印工同时提交同一份试印册只产生一张准入证，重复提交返回同一单；失败后的重试把原单重置回排队，不新增计算单。近 5,000 条读数整单分析预算 8 秒（实测约 0.03 秒）。

种子文件名为 `松螺_藏书票试印墨层_2026-11-25.csv`。CSV 按下表顺序提供字段，最多 5,000 行。样本编号在同一数据版本内唯一。服务用规范化行内容的 SHA-256 对导入去重并保留实际计算所用的输入版本。

| 列 | 用途 | 类型 | 范围或选项 |
|---|---|---|---|
| `sample_id` | 试印片 | text | 见业务口径 |
| `split` | 试印阶段 | text | `基准`、`留出`、`待查` |
| `paper` | 承印纸面 | text | `厚竹纸`、`压光棉纸` |
| `batch` | 试印批编号 | text | 见业务口径 |
| `density` | 反射光密度 | number | 0.1 至 3 |
| `ink_mass` | 墨层增重（mg/m²） | number | 50 至 3000 |

计算参数为 **单侧尾部比例**，取值 0.01 至 0.25，默认 0.1。在 `POST /api/runs` 的 JSON 中使用 `parameter` 字段传入。

## 一次当班交接

1. 08:10 印工导出松螺_藏书票试印墨层_2026-11-25.csv。
2. 08:25 检查厚竹纸与压光棉纸各自 72 张基准、24 张留出，两种纸各有 8 张待查。
3. 08:45 以双侧 10% 尾部阈值提交分位定位单。
4. 08:50 检查 SL-Z01 光密度为历史最低之外，SL-C01 同时保留为常规抽检。
5. 09:02 拉取批漂移清单，竹纸批整体向低位移动，棉纸批维持试印。
6. 09:15 复核员签发隔离批样张，由领印员复测两项读数。

## 快速启动

在本项目根目录执行。复制示例环境前先检查是否已有 `.env`。示例中的连接口令供本机演示，部署时为每个项目设置独立的 JWT 密钥和数据库口令。

```sh
test -e .env || cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:19451/healthz
```

API 使用 `http://127.0.0.1:19451`，接口定义为 `/openapi.json`。数据库端口为 `127.0.0.1:17951`。Nginx 网关、FastAPI、Python worker、MySQL 8.0 和 Redis 组成完整服务。数据库、队列缓存和 CSV 文件使用各自的命名卷。

| 演示账号 | 权限 |
|---|---|
| `analyst@demo.local` | 读取，导入 CSV，提交计算 |
| `reviewer@demo.local` | 读取，签发或暂缓交接 |
| `viewer@demo.local` | 只读，下载结果和已签发的交接单 |

演示账号共用密码 `Yangfan-demo-2026`。关闭自动初始化可设 `SEED_DEMO=false`，也可以执行上述 seed 命令手动初始化。已有数据和账号保留原有内容。

## API 流程

| 操作 | 接口 | 要点 |
|---|---|---|
| 获取 JWT | `POST /api/auth/login` | JSON 包含 `email` 和 `password`。后续请求传 `Authorization: Bearer <token>` |
| 查看数据 | `GET /api/datasets` | 返回数据版本与校验和。附加 `/{dataset_id}/csv` 下载有效 CSV 样板 |
| 导入数据 | `POST /api/datasets` | JSON 包含 `name` 与完整 CSV 字符串 `csv` |
| 创建计算 | `POST /api/runs` | JSON 包含 `dataset_id`、`label`、`parameter`，返回计算 ID |
| 取结果 | `GET /api/runs/{run_id}` | 等待 `succeeded` 或 `failed`，完成后附加 `/csv` 下载结果 |
| 查业务交接建议 | `GET /api/domain/proof-batch-drift/{run_id}` | 返回项目专用的工位、样本或处置摘要 |
| 签审 | `POST /api/runs/{run_id}/review` | JSON 包含 `decision`、`samples`、`note` |
| 下载交接单 | `GET /api/runs/{run_id}/handoff.csv` | 签发后可下载，包含选中样本与交接记录 |
| 查审计 | `GET /api/audit` | 最近 100 条业务变更 |

可用 Python 标准库解析登录返回的 JWT：

```sh
API=http://127.0.0.1:19451
TOKEN=$(curl -fsS "$API/api/auth/login" -H 'Content-Type: application/json' \
  -d '{"email":"analyst@demo.local","password":"Yangfan-demo-2026"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -fsS "$API/api/datasets" -H "Authorization: Bearer $TOKEN"
```

## 开发与运行

- `backend/src/business` 实现本项目的输入、算法和业务交接，主要模块为 `algorithm.py`, `demo.py`, `drift.py`, `handoff.py`, `percentiles.py`, `profile.py`, `proofs.py`, `routes.py`。
- `backend/src/routes`、`controllers`、`services` 处理 HTTP、数据版本、异步执行、签审、导出和审计。
- `backend/src/models`、`schemas` 定义持久化和接口数据。角色 `analyst/reviewer/viewer`、任务状态 `queued/running/succeeded/failed`、决定 `approve/hold` 定义在 `backend/src/constants/workflow.py`，被路由、worker、请求模型和数据模型使用。
- `backend/migrations/bootstrap.py` 初始化数据库表。修改代码后可执行 `docker compose up -d --build --wait` 重新装载。
- 本地开发可以先用 Compose 单独启动 `db` 和 `redis`，再在 `backend` 中按 `requirements.txt` 安装 Python 3.11 依赖。通过 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`JWT_ISSUER` 和可写的 `ARTIFACTS_DIR` 配置进程，运行 `uvicorn src.main:app --port 8000` 与 `python -m src.worker`。开发机的 Redis 可使用本地实例或为容器配置临时回环端口。
- 单元与端到端测试不依赖 Docker/MySQL，使用内存 SQLite 与假 Redis：在 `backend` 目录执行 `python3 -m pytest tests/`。覆盖并列秩与有效尾部、复测上限与同刻度截断、三态批次结论、KS 对拍、5,000 行 8 秒性能预算、并发幂等与完整 HTTP 工作流。
- `docker compose down` 停止本项目服务并保留数据卷。需要清空模拟数据时手动执行 `docker compose down -v --remove-orphans`。
- 业务示例均为模拟数据。模型输出供交接与现场复核。项目授权沿用工作区及交付方约定。

[验收记录](../../test-artifacts/yangfan-12-woodcut-ink/TESTING.md)

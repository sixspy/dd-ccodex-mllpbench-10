# MLLPBench 医院 HL7/MLLP 接口机母仓

**所属领域**：系统与存储 · 畸形字节流对抗编解码  
**场景**：住院系统集成 · HL7 v2 文本经 MLLP 帧界（`0x0B` … `0x1C 0x0D`）进出；消息**落地册**与**拒收廊**分轨。

与 `50-walseg`（WAL 页式段卷）、`pulsegrid` / `ribwave` / `drumcan` 线**架构正交**：本仓不使用 WAL 页或槽本，切口通过 **段型目录**（`seg_catalog/segments/<段型>/`）发现登记。

## 一键起栈

```bash
docker compose up -d --build
```

浏览器打开：`http://127.0.0.1:15435/`  
默认值班账号：`mllp01` / `mllp01`

## 本地开发（秒级 pytest）

```powershell
cd projects/51-mllpbench
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
$env:PYTHONPATH="backend"
$env:MLLPBENCH_DB="data/mllpbench.sqlite"
$env:MLLPBENCH_FIXTURES="fixtures"
uvicorn mllpbench.app:app --host 127.0.0.1 --port 15426
```

另开终端：

```powershell
pytest -q
python scripts/count_loc.py
```

## 目录要点

| 路径 | 说明 |
| --- | --- |
| `backend/mllpbench/framing/` | MLLP 编解码与字节流扫描 |
| `backend/mllpbench/hl7/` | 段扫描、转义、校验 |
| `backend/mllpbench/router/` | 院内路由档案与环检测 |
| `backend/mllpbench/ledger/` | 落地册 / 拒收廊 / 归档读 |
| `backend/mllpbench/seg_catalog/` | **段型目录**切口登记（15 空桩） |
| `static/` | Vue3 控制台：入站大厅、落地册、拒收廊、段型目录 |
| `fixtures/` | 患者名册、归档 HL7 样本 |

## 环境变量

- `MLLPBENCH_DB`：SQLite 路径（默认 `data/mllpbench.sqlite`）
- `MLLPBENCH_FIXTURES`：种子目录（默认 `fixtures`）

## 孤立 ACK 验收（切口 10 · ack_without_msg）

主链路「孤立 ACK 无在途禁升落地册」：无在途原单的 ACK 字节帧不进正式
落地册、不进在途，原始字节冻结进**拒收廊留证廊**（`version=1`，永久冻结）；
仅累加「孤立应答拒纳数」。值班核对原单号后可派生 `version>=2` 版本帧，
重过在途状态校验后按新版本入册。

判定口径唯一来源：`backend/mllpbench/ledger/orphan_ack.py`；三面
（在途关联面 / 落地主表 / 入站提示区）读 `ledger/observability.py` 的同一份快照。

```bash
# 进程内真实端点（自动起临时库）
PYTHONPATH=backend python3 scripts/probe_orphan_ack.py
# 对已运行服务做真实 HTTP 验收 + 洪流压测
docker compose up -d --build
PYTHONPATH=backend python3 scripts/probe_orphan_ack.py --bench --base-url http://127.0.0.1:15435
```

退出码 0 需同时满足：三面同源、并发双投不双写、洪流不崩、P95 拦截延迟
在药房响应预算内（默认 200ms，可 `--latency-ms` 调整）。**验收禁止只静态
阅读源码**：`probe_orphan_ack.py` 实际投送 MLLP 字节帧并核对落地册与计数。

页面复核：入站大厅右上副横幅与「最近报告」红/黄/绿语义、拒收廊留证廊表格与
派生重绑按钮、落地册状态胶囊、段型目录 ACK 已接线标记。

## 切口空桩（段型目录）

共 15 个 slug，见 `ops/plans/50-52_系统存储_畸形字节流_三仓切口规划.md` 中 `51-mllpbench` 表；`wired()` 均为 `false`，供后续功能题埋雷。
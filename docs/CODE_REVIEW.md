# 代码审查报告：星穹铁道抽卡模拟器

- **审查对象**：`src/main.py`（核心抽卡逻辑）、`src/web_dashboard.py`、`src/data_analytics/*`、`config.py`、`README.md`、`requirements.txt`
- **不参与结论**：`src/archive/`（旧版本存档，仅在文末备注）
- **审查方式**：逐行静态阅读 + 复刻概率逻辑做 30 万抽模拟 + 检查依赖版本与文件路径
- **环境说明**：本机 MySQL 当前无法连接，因此没有做端到端运行；涉及数据库的结论基于代码与仓库内文件推断

---

## 一、结论速览

| 维度 | 结论 |
|---|---|
| 5 星概率模型 | ✅ **正确**。前 73 抽 0.6%，第 74 抽起每抽 +6%，第 90 抽 100% |
| 单次会话内的水位统计 | ✅ **正确**。出金时先记录 `pity_counter` 再清零，非出金记录当前值 |
| 跨会话水位统计 | ❌ **有系统性偏差**。重启后 `pity_counter`、`is_guaranteed` 归零，但数据库继续累积 |
| 单抽 / 十连一致性 | ✅ 规则一致，没有重复入库；旧版的 `is_up_status` 未定义 Bug 已修复 |
| 数据分析脚本 | ❌ `local_analysis.py` 路径必现 `FileNotFoundError`；`self_analysis.py` 空表必现 `ZeroDivisionError` |
| 可复现性 | ⚠️ 仓库里没有 `gacha_logs` 建表语句，README 指向的"README 底部"并不存在 |
| 安全 | ⚠️ MySQL 密码被硬编码在两个**已被 git 跟踪**的文件里 |
| 可维护性 | ⚠️ 单抽与十连约 120 行复制粘贴；全局可变状态；魔法数字散落 |

**总评**：核心概率没有发现"算错概率"级别的 P0 问题，这一点可以先放心。当前最值得优先处理的是 **P1-1（跨会话水位 / 大保底丢失）** 和 **P1-2 / P1-3（分析脚本直接跑不起来）**；风格上最大的问题是单抽/十连整段复制，建议把 `src/archive/03_oop_console.py` 里已经写好的 `GachaEngine` 提升为正式模块。

---

## 二、概率计算核对（重点）

### 2.1 实际生效的概率表

`pity_counter` 在判定前已经 `+1`（`main.py:87`、`main.py:156`），所以它表示"本次是连续未出金后的第几抽"。

| `pity_counter` | 走的分支 | 实际概率 |
|---|---|---|
| 1 ~ 72 | `pity_counter < 73`（`main.py:90`） | 0.6% |
| **73** | 落到 `else`（`main.py:94-95`），`(73-73)*0.06 = 0` | **0.6%** |
| 74 | `else` | 6.6% |
| 75 | `else` | 12.6% |
| … | … | … |
| 88 | `else` | 90.6% |
| 89 | `else` | 96.6% |
| 90 | `pity_counter >= 90`（`main.py:92`） | 100% |

结论：**数学上是对的**，`pity_counter < 73` 配合 `else` 里的 `(pity_counter - 73)`，让第 73 抽仍然拿到 0.6%，正好等价于"前 73 抽基础概率、第 74 抽开始软保底"。

但这段写法有一个**可读性陷阱**：条件写的是 `< 73`，看起来像"只覆盖 1~72"，第 73 抽是靠 `else` 里乘 0 兜住的。以后如果有人把它"简化"成 `<= 73`，却忘了改 `(pity - 73)`，概率就会整体错位一抽。建议直接写成区间语义：

```python
# src/main.py:90-95 与 159-165 两处同步修改
SOFT_PITY_START = 74   # 第 74 抽起进入软保底
HARD_PITY = 90

if pity_counter >= HARD_PITY:
    current_probability = 1.0
elif pity_counter < SOFT_PITY_START:      # 1~73
    current_probability = BASE_RATE
else:                                      # 74~89
    current_probability = BASE_RATE + (pity_counter - (SOFT_PITY_START - 1)) * SOFT_STEP
```

这样第 73 抽归入基础概率分支，第 74 抽明确进入软保底，不需要靠"乘 0"来解释。

### 2.2 模拟验证

按上面的概率表复刻，跑 30 万抽：

```
模拟 4806 金，平均 62.406 抽/金，最大水位 86
P(需要第 90 抽才出金) = 7.227e-08（约 1384 万个金出现一次）
```

- 平均 **62.4 抽/金**，与官方综合概率对应的约 62.5 抽吻合，说明概率表没有算错。
- 软保底把绝大多数出金压在 74~86 抽，所以 30 万抽样本里最大只到 86，**这是正常的**，不代表 90 抽硬保底失效。
- `pity_counter >= 90` 这个分支实际几乎走不到，但作为硬保底保留是正确的，不要删。

### 2.3 随机数比较方式

`main.py:98`、`main.py:167`：

```python
x = random.randint(1, 1000) / 1000
...
if x <= current_probability:   # main.py:102, main.py:169
```

- 这**不是 bug**：`randint(1,1000)/1000` 只会产生 0.001~1.000，配合 `<=`，0.6% 正好命中 6/1000，边界是精确的。实测命中率 0.00595 / 0.06578 / 0.96548，符合预期。
- 但它把概率量化到 0.1%，且 `<=` 与 `<` 的边界很微妙，不 Pythonic。建议改成：

```python
if random.random() < current_probability:
```

**注意**：`random.random()` 是连续分布，必须用 `<`；如果改成 `random.random()` 却保留 `<=`，在浮点边界上会引入 1/2^53 级别的偏差（可忽略但没必要）。两者要成对替换。

同理，`main.py:120`、`main.py:190` 的 `random.choice([True, False])` 可以换成 `random.random() < UP_RATE`，并把 `UP_RATE = 0.5` 提为常量，方便以后改成 55% 之类的规则。

---

## 三、水位（pity）统计核对

### 3.1 单次会话内：正确 ✅

出金时（`main.py:104-105`、`main.py:174-175`）：

```python
actual_pity = pity_counter   # 先保存"第几抽出金"
pity_counter = 0             # 再清零
...
save_to_db(..., actual_pity, True, is_up_status)
```

非出金时（`main.py:139`、`main.py:211`）保存当前 `pity_counter`。这保证：

- 出金行的 `pity_value` = 距上一金的实际抽数（含本次）；
- 非出金行的 `pity_value` = 当前连续未出金数；
- 十连中途出金后，后续抽的水位从 1 重新开始，跨 10 抽边界也正确。

**旧版的 `pity_counter + 1` 重复计数已经修掉了，`is_up_status` 未定义的问题也不在当前 `main.py` 里**（`src/archive/main.py:103` 仍然保留着旧 Bug，见文末备注）。

### 3.2 跨会话：有系统性偏差 ❌（P1）

`main.py:42-43`：

```python
pity_counter = 0
is_guaranteed = False
```

程序每次启动都把这两个状态清零，但 `gacha_logs` 是**追加写入、永久累积**的。于是：

- 如果上一次退出时水位是 50，下一次启动后第 1 抽出金，数据库会记 `pity_value = 1`，而真实"距上一金"是 51；
- 看板 `web_dashboard.py:30` 对所有出金行的 `pity_value` 求平均，于是"平均出金水位"会系统性偏低；
- 更严重的是**大保底状态丢失**：上一次出金歪了（`is_up = 0`，本应下次必 UP），重启后 `is_guaranteed` 又是 `False`，下一次出金重新变成 50/50，UP 获取率被拉低。

我用"每次会话只抽 5 抽就退出、重启后水位归零、真实水位跨会话延续"做了 2 万次会话的模拟：

```
DB 口径平均水位 : 2.908 抽
真实平均水位   : 60.938 抽
偏差           : -58.030 抽
DB 中最大 pity : 5（真实最大 85）
```

5 抽/会话是很极端的情况，偏差会随单次会话变长而缩小；但只要用户会中途退出，偏差就存在。这也是"看板数字和实际体验对不上"的最可能原因。

**修复方向（三选一，按推荐顺序）**：

1. **启动时从 DB 恢复状态**（改动最小）：

```python
def load_progress(cursor):
    """返回 (当前水位, 是否大保底)。"""
    cursor.execute(
        "SELECT pity_value, is_gold FROM gacha_logs ORDER BY id DESC LIMIT 1"
    )
    row = cursor.fetchone()
    pity = 0 if (not row or row[1]) else row[0]

    cursor.execute(
        "SELECT is_up FROM gacha_logs WHERE is_gold = 1 ORDER BY id DESC LIMIT 1"
    )
    last_gold = cursor.fetchone()
    guaranteed = bool(last_gold and last_gold[0] == 0)
    return pity, guaranteed
```

需要表上有自增 `id`（或可靠的 `pull_time`）作为排序键；当前仓库没有建表语句，见 P1-4。

2. 增加 `session_id`，看板只统计"完整会话"（以出金结束的会话），并单独展示"进行中水位"。
3. 明确产品语义：如果这就是"每次运行都是全新模拟"，那就不要在看板上用全量历史算"平均出金水位"，而应标注"仅统计本次会话"。

### 3.3 另一个口径问题：`pity_value` 既表示"出金消耗"又表示"当前水位"

同一列在不同行含义不同（出金行是本次消耗，非出金行是当前进度）。看板目前只在 `gold_df` 上求平均，所以没出错；但任何人写 `df['pity_value'].mean()` 都会得到无意义的数。建议：

- 列名改为 `pity_at_pull`，或
- 拆成 `pity_before` + `is_gold`（旧版 `03_oop_console.py` 的做法），出金消耗用 `pity_before + 1` 计算，语义最清晰。

---

## 四、问题清单

### P1（优先修）

| ID | 位置 | 问题 | 建议 |
|---|---|---|---|
| P1-1 | `src/main.py:42-43`、`src/web_dashboard.py:30` | 跨会话水位/大保底状态丢失，平均水位偏低 | 启动时从 DB 恢复，或加 `session_id` 并改统计口径 |
| P1-2 | `src/data_analytics/local_analysis.py:15-18` | CSV 路径指向 `src/data_analytics/gacha_data.csv`，实际文件在 `data/gacha_data.csv`，必现 `FileNotFoundError` | 用 `Path(__file__).resolve().parents[2] / "data" / "gacha_data.csv"` |
| P1-3 | `src/data_analytics/self_analysis.py:17` | 空表时 `total_pulls = 0`，除法直接 `ZeroDivisionError` | 先判断 `total_pulls`，再算 `win_rate` |
| P1-4 | `README.md:7-8`、`src/data_analytics/gacha_queries.sql:29` | README 要求复制 `config/config.example.py`（不存在）；说建表见"README 底部"（没有）；SQL 查的是 `pulls` 表，主程序写的是 `gacha_logs` | 补 `sql/schema.sql`，统一表名，修正 README |
| P1-5 | `src/web_dashboard.py:14`、`src/data_analytics/self_analysis.py:7` | MySQL 密码硬编码在**已跟踪**文件里（原文明文已在此处打码） | 改用 `config.DB_CONFIG` 或环境变量；已提交的密码建议更换 |

#### P1-2 修复示例

```python
from pathlib import Path

csv_path = Path(__file__).resolve().parents[2] / "data" / "gacha_data.csv"
df = pd.read_csv(csv_path)
```

`parents[0]` 是 `data_analytics`，`[1]` 是 `src`，`[2]` 才是项目根目录。

#### P1-3 修复示例

```python
total_pulls = len(df)
if total_pulls == 0:
    print("数据库里还没有抽卡记录。")
    raise SystemExit(0)

total_golds = int(df["is_gold"].sum())
win_rate = total_golds / total_pulls * 100
```

#### P1-4 建议补充的建表语句

仓库里目前**没有任何 `CREATE TABLE gacha_logs`**（`grep` 只能找到 `03_oop_console.py` 里 SQLite 的 `pulls` 表）。建议在 `sql/schema.sql` 中明确：

```sql
CREATE TABLE IF NOT EXISTS gacha_logs (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    pull_time   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    session_id  CHAR(36) NOT NULL,
    pull_index  INT NOT NULL,          -- 全局抽卡序号
    pull_type   VARCHAR(8) NOT NULL,   -- 单抽 / 十连
    pity_value  INT NOT NULL,
    is_gold     TINYINT(1) NOT NULL,
    is_up       TINYINT(1) NULL,       -- 非出金为 NULL
    INDEX idx_session (session_id),
    INDEX idx_time (pull_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

同时 `gacha_queries.sql` 里的 `pulls` 要么改名为 `gacha_logs`，要么注明"该文件对应旧版 SQLite 存档，不适用于当前 MySQL 库"。另外该文件第 5 组查询没有按 `run_id` 过滤，而旧版 `pull_id` 每次运行都从 1 开始，多批次混在一起算 UP 间隔会出错。

#### P1-5 修复示例

```python
# src/web_dashboard.py
from sqlalchemy import URL, create_engine
from config import DB_CONFIG

engine = create_engine(URL.create(
    "mysql+pymysql",
    username=DB_CONFIG["user"],
    password=DB_CONFIG["password"],
    host=DB_CONFIG["host"],
    database=DB_CONFIG["database"],
))
```

用 `URL.create` 还能顺带解决"密码含 `@` / `:` 时 URL 解析失败"的问题。注意不要直接 `URL.create(..., **DB_CONFIG)`：`URL.create` 的参数名是 `username`，而且它不认识 `autocommit` 键，会抛 `TypeError`。

---

### P2（应该修）

| ID | 位置 | 问题 | 建议 |
|---|---|---|---|
| P2-1 | `src/web_dashboard.py:50,53` | `x=gold_df.index + 1` 是原始行号（全局抽卡序号），不是"第几个金"；坐标轴标签却写"出金次数 (第几个金)" | 用 `range(1, len(gold_df)+1)`，或把标签改成"抽卡序号" |
| P2-2 | `src/web_dashboard.py:16,83` | `SELECT *` 没有 `ORDER BY`，`tail(10)` 和折线顺序依赖数据库返回顺序 | `ORDER BY pull_time, id` |
| P2-3 | `src/data_analytics/local_analysis.py:48` | `range=(1, 90)` 右开区间，**第 90 抽会被排除**；`bins=90` 与 89 的跨度也不匹配 | `range=(0.5, 90.5), bins=90` 或 `bins=range(1, 92)` |
| P2-4 | `src/web_dashboard.py:57` vs `local_analysis.py:51` | 软保底线一处画 73、一处画 74；实际概率从第 74 抽开始跳变 | 统一为 74，或标注"73 抽后开始提升" |
| P2-5 | `src/main.py:149` | 十连一开始就 `total_pulls += 10`；若中途异常/用户 Ctrl+C，计数器会比实际多 | 每抽成功入库后再累加，或统计直接以 DB 为准 |
| P2-6 | `config.py:6`、`src/main.py:24-26` | `autocommit=True` 又 `commit()` / `rollback()`；autocommit 下每条语句已提交，`rollback()` 撤不回 | 二选一：保持 autocommit 并删掉 commit/rollback，或 `autocommit=False` 并保留事务 |
| P2-7 | `src/main.py:17,235` | `exit()` 依赖 `site` 模块；退出时没有 `db.close()` | `sys.exit(1)`；用 `try/finally` 或 `contextlib.closing` 关闭连接 |
| P2-8 | `src/main.py:135,139,207,211` | `pull_index` 单抽永远是 1，十连是 1~10，不是全局序号，无法排序/做窗口统计 | 增加全局 `pull_id`，`pull_index` 改名为 `batch_index` |
| P2-9 | `src/main.py:36-39,75,219-231` | 控制台"累计抽卡次数"只是本次进程的计数，重启归零，与数据库全量口径不一致 | 启动时从 DB 读取，或标签改为"本次会话" |
| P2-10 | `src/main.py:139,211` | 非出金写 `is_up=None`；若建表时 `is_up` 是 `NOT NULL`，这些行会插入失败，而 `save_to_db` 只打印不中断 | 确认列可空；或非出金存 0 并另加 `is_five_star` 区分 |

#### P2-1 修复示例

```python
gold_plot = gold_df.reset_index(drop=True)
gold_plot["gold_no"] = gold_plot.index + 1
fig_line = px.line(
    gold_plot,
    x="gold_no",
    y="pity_value",
    ...
)
```

#### P2-2 修复示例

```python
df = pd.read_sql(
    "SELECT * FROM gacha_logs ORDER BY pull_time, id",
    engine,
)
```

如果表上没有 `id`，至少 `ORDER BY pull_time`，并接受同一秒内顺序不稳定的可能。

#### P2-5 / P2-6 说明

`save_to_db`（`main.py:22-27`）把异常吞掉只打印，调用方无法知道是否成功。建议返回 `bool`：

```python
def save_to_db(...) -> bool:
    try:
        cursor.execute(sql, (...))
        return True
    except pymysql.MySQLError:
        logger.exception("写入 gacha_logs 失败")
        return False
```

主循环只有在写入成功时才更新 `total_pulls/total_golds`，避免"界面统计和看板对不上"。

---

### P3（风格 / 可维护性）

| 位置 | 现状 | 建议 |
|---|---|---|
| `src/main.py:83-143` 与 `145-217` | 单抽、十连各写一遍概率、出金、歪卡、打印、入库，约 120 行重复 | 抽成 `pull_once()` + `reveal()`，十连直接循环调用 |
| `src/main.py:90-95` 与 `159-165` | 概率公式重复两份 | 提取 `five_star_rate(pity)` |
| `src/main.py:36-43` | 6 个全局变量在主循环里到处修改 | 收进 `SessionStats` / `GachaEngine` 实例 |
| `src/main.py:12-17,46-238` | 模块顶层连数据库、打字机欢迎、直接进入交互；`import src.main` 会连库并开始游戏 | 全部收进 `main()`，加 `if __name__ == "__main__":` |
| `src/main.py:7` | `sys.path.append(...)` 临时改路径 | 把 `config.py` 放进包内，或用 `python -m` / `pathlib` 显式加载 |
| `src/main.py:98,167` | `random.randint(1,1000)/1000` | `random.random()` |
| `src/main.py:120,190` | `random.choice([True, False])` | `random.random() < UP_RATE` |
| `src/main.py:155,178,207,211,212` | `for i in range(10)` + 到处 `i+1` | `for i in range(1, 11)` |
| `src/main.py:184,192,199` | `print(f"\n\t\033[1;3;33m", end="")`：f-string 没有占位符，`end=` 前少空格 | `print("\n\t\033[1;3;33m", end="")` |
| `src/main.py:140,212` | 非出金打印"抽卡失败"（其实出了 3/4 星） | 改为"未出五星" |
| `src/main.py:202` | 十连"歪了"分支少了 `⭐⭐⭐⭐⭐`，与单抽/UP 分支不一致 | 统一文案 |
| `src/main.py:81` | `choice` 没有 `.strip()`，输入 `" 1 "` 会被判无效 | `input(...).strip()` |
| `src/main.py:53-61` | 充值输入校验内联 | 提取 `ask_int(prompt, minimum)` |
| `src/web_dashboard.py:68` | `value_counts().reset_index()` 的列名随 pandas 版本变化（pandas 2+ 才保证计数列叫 `count`；旧版可能是 `index`/`is_up`，甚至和索引重名） | `value_counts().rename_axis("is_up").reset_index(name="count")` |
| `src/web_dashboard.py:60,78,83` | `use_container_width=True` 是旧写法 | 新版 Streamlit 可用 `width="stretch"`（可选） |
| `src/data_analytics/local_analysis.py:12` | 函数/语句中间 `import os` | 移到文件顶部 |
| `src/data_analytics/self_analysis.py:54` | `plt.savefig("gacha_plot.png")` 写到当前工作目录 | 用 `Path(__file__).parent / "gacha_plot.png"` 或 `data/` |
| `requirements.txt` | 依赖全部未锁版本 | 至少 `pandas>=2`、`streamlit>=1.30`，或用 lock 文件 |
| `config.py:4` | 密码明文、弱口令；未显式 `charset` | 环境变量；`charset="utf8mb4"`（`pull_type` 存中文） |

#### 推荐的 Pythonic 重构骨架

```python
# src/gacha_engine.py —— 纯逻辑，不打印、不碰数据库
from dataclasses import dataclass
import random

BASE_RATE = 0.006
SOFT_PITY_START = 74
HARD_PITY = 90
SOFT_PITY_STEP = 0.06
UP_RATE = 0.5

def five_star_rate(pity: int) -> float:
    """pity：本次是连续未出金后的第几抽（从 1 开始）。"""
    if pity >= HARD_PITY:
        return 1.0
    if pity < SOFT_PITY_START:            # 1~73
        return BASE_RATE
    return BASE_RATE + (pity - (SOFT_PITY_START - 1)) * SOFT_PITY_STEP

@dataclass(frozen=True)
class PullResult:
    pity_value: int          # 出金时=本次消耗抽数；未出金时=当前水位
    is_gold: bool
    is_up: bool | None
    guaranteed_after: bool   # 本次之后"下次五星必 UP"的状态
    pity_after: int

def pull_once(pity: int, guaranteed: bool) -> PullResult:
    n = pity + 1
    if random.random() >= five_star_rate(n):
        return PullResult(n, False, None, guaranteed, n)
    is_up = guaranteed or random.random() < UP_RATE
    return PullResult(n, True, is_up, not is_up, 0)
```

改造后，单抽/十连的主循环可以缩成：

```python
result = pull_once(pity, guaranteed)
save_to_db("单抽", 1, result.pity_value, result.is_gold, result.is_up)
pity, guaranteed = result.pity_after, result.guaranteed_after
reveal(result)
```

十连只是 `for _ in range(10)` 循环调用，概率规则只存在一处，`is_up_status` 未定义这类 Bug 从结构上就不可能再出现。

另外，`src/archive/03_oop_console.py` 已经有 `GachaEngine`、`PullRecord`、常量区、批量模拟和导出，是很合适的重构起点；它的 `_five_star_rate`（`03_oop_console.py:80-87`）同样建议按上面的区间写法调整可读性。

---

## 五、建议的测试

项目目前没有测试。概率逻辑是最适合单测的部分：

```python
import pytest
from gacha_engine import five_star_rate, pull_once

@pytest.mark.parametrize("pity, expected", [
    (1, 0.006),
    (73, 0.006),   # 第 73 抽仍是基础概率
    (74, 0.066),   # 软保底第一抽
    (75, 0.126),
    (89, 0.966),
    (90, 1.0),
])
def test_rate(pity, expected):
    assert five_star_rate(pity) == pytest.approx(expected)

def test_pity_resets_only_on_gold():
    for _ in range(100):
        r = pull_once(10, False)
        assert r.pity_after == (0 if r.is_gold else 11)

def test_guaranteed_gold_is_up():
    # 把随机数固定成必出金，验证大保底分支
    ...
```

再加一个统计性测试（跑 20 万抽，断言均值在 61.5~63.5 之间），可以防止以后改公式时无意破坏期望值。

---

## 六、建议的修复顺序

1. **P1-5**：把密码从 `web_dashboard.py` / `self_analysis.py` 移走，并更换已泄露的口令（安全优先）。
2. **P1-2 / P1-3**：让两个分析脚本能直接跑起来（路径、除零）。
3. **P1-4**：补 `sql/schema.sql`，统一 `gacha_logs` / `pulls`，修正 README 的 `config` 路径。
4. **P1-1**：确定"会话是否连续"的产品语义；若连续，启动时恢复水位与大保底。
5. **P2**：看板 x 轴、`ORDER BY`、直方图边界、软保底 73/74、事务与计数。
6. **P3**：抽出 `GachaEngine`，补测试；这一步做完，第 4、5 步的很多问题会自然消失。

---

## 附录：`src/archive/` 备注

- `src/archive/main.py:103` 仍然在 `is_up_status` 赋值之前就调用 `save_to_db`（会 `NameError`），并且第 132 行又重复存了一次；这是当前 `src/main.py` 已经修掉的历史 Bug。
- `src/archive/02_primary.py` 没有落库逻辑，属于更早版本。
- 建议给 `src/archive/` 加一个 `README` 或 `deprecated` 标记，避免以后误把存档当入口运行。

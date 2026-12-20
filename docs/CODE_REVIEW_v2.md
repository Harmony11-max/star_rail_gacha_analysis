# 代码审查报告 v2（当前 HEAD `e39ea4d`）

- **审查对象**：<https://github.com/Harmony11-max/star_rail_gacha_analysis>，当前提交 `e39ea4d`
- **对照结果**：本地 `HEAD`、`origin/main` 与 GitHub API 返回的最新提交都是 `e39ea4d`，审查开始时工作区干净
- **审查方式**：逐行阅读 + 100,000 抽概率复刻 + 卡方检验复算 + `py_compile` 语法检查
- **限制**：本机 MySQL 当前不可连接，未做端到端运行；数据库相关结论基于代码和 `sql/schema.sql` 推断
- **与 v1 的关系**：`docs/CODE_REVIEW.md` 是 v1（基于 `d2a72b5`），其中不少问题已经修好；本报告只列**当前仍存在 / 新发现**的问题

---

## 一、总体判断

这一轮更新质量不错，v1 的大部分 P1 都处理了：

- `session_id` + `load_progress()` 让交互模式的水位和大保底可以跨会话恢复；
- `sql/schema.sql` + `config.example.py` + README 把复现链路补齐了；
- 看板出金横坐标改成 `gold_no`，不再拿数据库行号当“第几个金”；
- `self_analysis.py` 补了空表判断；
- 密码从当前跟踪的文件里移走了。

但新加的**统计推断脚本**和**数据口径**还有几个会影响结论的问题。最值得先处理的是：

1. `requirements.txt` 没写 `scipy` / `numpy`，新环境跑 `local_analysis.py` 直接 `ModuleNotFoundError`；
2. `local_analysis.py` 的卡方检验分组边界和理论分布对不上，且 90 抽组的期望频数远小于 5，p 值不可解释；
3. `local_analysis.py` 没有空数据保护，没有模拟数据时会在第 45 行 `ZeroDivisionError`；
4. `self_analysis.py` 仍然读全表，会把 10 万条模拟数据混进“自己的抽卡分析”；
5. 如果你本机已有旧的 `gacha_logs` 表，`schema.sql` 的 `CREATE TABLE IF NOT EXISTS` 不会补 `session_id` / `id`，新代码会写库失败。

---

## 二、v1 问题状态

| v1 编号 | 状态 | 当前证据 / 说明 |
|---|---|---|
| P1-1 跨会话水位 / 大保底丢失 | ✅ 已修（有历史数据残留） | `main.py:87-97` 新增 `load_progress()`，`main.py:113` 启动时恢复；只对修复后的新数据完全准确 |
| P1-2 `local_analysis.py` CSV 路径 | ✅ 已修 | 改为直连 MySQL（`local_analysis.py:24-34`），不再依赖 CSV 路径 |
| P1-3 `self_analysis.py` 空表除零 | ✅ 已修 | `self_analysis.py:24-26` 已判空 |
| P1-4 schema / README / SQL 不一致 | ⚠️ 部分修复 | `sql/schema.sql` 和 README 已补；但 `gacha_queries.sql` 仍是旧 `pulls` schema，见 P2-5 |
| P1-5 密码硬编码 | ✅ 源代码已修 | `web_dashboard.py:7`、`self_analysis.py:6` 改为读 `config`；v1 报告里的密码已打码；旧密码仍在 git 历史里，见文末安全备注 |
| P2-1 看板出金横坐标 | ✅ 已修 | `web_dashboard.py:65-70` 用 `gold_no` |
| P2-2 查询缺 `ORDER BY` | ❌ 仍在 | `web_dashboard.py:29-32`、`self_analysis.py:19` |
| P2-3 直方图 `range` 漏掉 90 | ✅ 已修 | `local_analysis.py:121` 改为 `range=(1, 91)` |
| P2-4 软保底 73 / 74 不一致 | ❌ 仍在 | `web_dashboard.py:77`、`self_analysis.py:56` 仍是 73；`local_analysis.py:124` 是 74 |
| P2-5 十连提前 `total_pulls += 10` | ❌ 仍在 | `main.py:235` |
| P2-6 autocommit 与 commit/rollback 混用 | ❌ 仍在 | `config.py:6`、`main.py:28-30` |
| P2-7 `exit()` / 连接未关闭 | ⚠️ 部分修复 | 模拟分支会 `db.close()`（`main.py:123,127`）；正常退出 `main.py:322` 仍未关闭，`main.py:19` 仍是 `exit()` |
| P2-8 `pull_index` 非全局 | ⚠️ 部分修复 | 新增 `global_pull_index`（`main.py:110`），但没有从 DB 恢复，每次启动又从 0 开始 |
| P2-9 会话统计冒充“累计” | ❌ 仍在 | `main.py:106-110,310-311` 仍是进程内计数 |
| P2-10 `is_up` 可空 | ✅ 已修 | `sql/schema.sql:12` 为 `NULL` |
| P3 单抽 / 十连重复 | ❌ 仍在 | `main.py:168-229` 与 `231-304` 仍是两份 |
| P3 其他风格项 | ❌ 大部分仍在 | `randint`、`random.choice`、`strip()`、f-string、magic number 等 |

---

## 三、当前 P1（优先修）

> 注意：本节及以下的 `P1-x` / `P2-x` 是 **v2 的当前问题编号**，和第二节表格里的 v1 编号不是同一套（例如 v1 的 P1-4 是 schema，本节 P1-4 是卡方期望频数）。

### P1-1 `requirements.txt` 缺少 `scipy` / `numpy`

**位置**：`requirements.txt:1-6`、`src/data_analytics/local_analysis.py:2,5`

```python
# local_analysis.py
import numpy as np
from scipy import stats
```

但 `requirements.txt` 只有 `pandas / matplotlib / pymysql / sqlalchemy / streamlit / plotly`。在干净环境里按 README 第 1 步安装后，运行：

```bash
python src/data_analytics/local_analysis.py
```

会直接：

```
ModuleNotFoundError: No module named 'scipy'
```

**建议**：

```text
numpy
scipy>=1.11
pandas>=2.0
matplotlib
pymysql
sqlalchemy>=2.0
streamlit
plotly
```

`scipy>=1.11` 是因为代码用了 `stats.t.interval(confidence=...)`；旧版 scipy 的参数名是 `alpha`，否则会 `TypeError`。`pandas>=2.0` 是因为 `web_dashboard.py:88-93` 依赖 `value_counts().reset_index()` 的 `count` 列名。

补充：`numpy` 通常会作为 pandas 的依赖被装上，所以真正会缺的是 `scipy`；但代码里直接 `import numpy as np`，显式写进 requirements 更稳妥。

---

### P1-2 `local_analysis.py` 没有空数据保护

**位置**：`src/data_analytics/local_analysis.py:39-45`

```python
total_pulls = len(df)
print(f"总抽卡次数：{total_pulls} 次")

five_stars = df[df['is_gold'] == 1].copy()
gold_count = len(five_stars)
gold_rate = gold_count / total_pulls * 100   # total_pulls == 0 时崩溃
```

如果数据库里还没有 `pull_type='模拟'` 的数据（或者第一次运行前忘了跑 `--sim`），这里会 `ZeroDivisionError`。即使 `total_pulls > 0` 但没有出金，`five_stars['pull_cost'].mean()` 也会是 `nan`，后面还会打出一张空图。

**建议**：

```python
if total_pulls == 0:
    print("⚠️ 还没有模拟数据，请先运行：python src/main.py --sim 100000")
    raise SystemExit(0)

five_stars = df[df["is_gold"] == 1].copy()
gold_count = len(five_stars)
if gold_count == 0:
    print("⚠️ 还没有出金记录，无法做分布检验。")
    raise SystemExit(0)

gold_rate = gold_count / total_pulls * 100
```

这样也顺便让 README 里的“先跑模拟”路径更明确。

---

### P1-3 卡方检验的分组边界和理论分布对不上

**位置**：`src/data_analytics/local_analysis.py:101-105`

```python
bins = [0, 73, 89, 90]
observed_counts, _ = np.histogram(five_stars['pull_cost'], bins=bins)
expected_counts = np.array(expected_props) * sample_size

chi2_stat, p_value = stats.chisquare(f_obs=observed_counts, f_exp=expected_counts)
```

`expected_props` 的三段是：

| 理论组 | 包含的抽数 |
|---|---|
| `p_1_73` | **1 ~ 73**（含 73） |
| `p_74_89` | **74 ~ 89**（含 89） |
| `p_90` | **90** |

但 `np.histogram` 的 `bins=[0, 73, 89, 90]` 实际分组是：

| 实际分组 | 包含的抽数 |
|---|---|
| `[0, 73)` | 1 ~ 72 |
| `[73, 89)` | **73 ~ 88** |
| `[89, 90]` | **89 ~ 90** |

也就是说，**73 被算进了第二组，89 和 90 被合并进了第三组**，和理论分布不是同一个划分。正确写法应该用半整数边界：

```python
bins = [0.5, 73.5, 89.5, 90.5]   # 1~73 / 74~89 / 90
```

或者直接做两段检验（推荐，原因见下一条）：

```python
bins = [0.5, 73.5, 90.5]          # 1~73 / 74~90
observed, _ = np.histogram(five_stars["pull_cost"], bins=bins)
expected = np.array([p_1_73, p_74_89 + p_90]) * sample_size
chi2_stat, p_value = stats.chisquare(f_obs=observed, f_exp=expected)
```

我用 10 万抽复刻了一份数据（1,600 个金，平均 62.45 抽）：

| 分组方式 | 观测频数 | 期望频数 | chi² | p |
|---|---|---|---|---|
| 当前 `[0,73,89,90]` | 552 / 1048 / 0 | 568.84 / 1031.16 / 0.0001 | 0.774 | 0.679 |
| 正确 `[0.5,73.5,89.5,90.5]` | 555 / 1045 / 0 | 568.84 / 1031.16 / 0.0001 | 0.523 | 0.770 |

这次样本的 p 值没有“翻车”，但检验的划分本身是错的；换一份数据或换样本量，结论可能就不一样。**不能因为这次 p > 0.05 就认为分组没问题。**

---

### P1-4 卡方检验的 90 抽组期望频数远小于 5

**位置**：`src/data_analytics/local_analysis.py:89,103-105`

90 抽才出金的概率约 `7.227e-08`。10 万抽、1,600 个金时，第三组的期望频数是：

```
1600 × 7.227e-08 ≈ 0.000116
```

卡方检验通常要求每个单元格的期望频数 ≥ 5，至少不能大量小于 1。这里的第三组实际上没有信息量，`scipy.stats.chisquare` 仍会算出一个 p 值，但它不满足检验假设，不能拿来下结论。

另外，`local_analysis.py:109-112` 的兜底文案也有问题：

```python
if p_value > 0.05:
    print("结论: P值 > 0.05，实际分布与理论推导高度一致！")
else:
    print("结论: 大样本下P值极小，但绝对误差极小，模型在业务上极度准确！")
```

p < 0.05 时，检验的结论是“拒绝原假设”，不能用“绝对误差极小”来反推“模型准确”；这是把**统计显著性**和**效应量**混在一起了。

**建议**：

- 用两段检验（1~73 vs 74~90），保证两组的期望频数都 ≥ 5；
- 90 抽的概率单独报告（“理论约 7.2e-8，本次样本未出现”），不放进卡方；
- 如果一定要保留三段，先检查 `expected_counts.min() >= 5`，不满足就合并尾部；
- 拒绝原假设时，报告效应量（各组实际占比 vs 理论占比的绝对差），而不是直接说“模型准确”。

---

### P1-5 旧库没有迁移脚本，`CREATE TABLE IF NOT EXISTS` 不会补列

**位置**：`sql/schema.sql:4`、`src/main.py:25,35,89,93`

`schema.sql` 用的是：

```sql
CREATE TABLE IF NOT EXISTS gacha_logs (...)
```

如果你本机已经有旧版本的 `gacha_logs` 表（没有 `session_id`，可能也没有 `id`），执行这个脚本**什么也不会改**：

- `main.py:25` / `main.py:35` 的 INSERT 现在带 `session_id`，会报 `Unknown column 'session_id'`；
- `save_to_db()` 把异常吞掉只打印“数据落盘失败”，游戏继续跑，但**这一整轮抽卡记录会静默丢失**；
- `main.py:89` / `main.py:93` 的 `ORDER BY id` 如果旧表没有 `id`，启动时就会直接报错。

README 第 2 步说“执行 schema.sql 自动创建数据库和数据表”，这句话对**新库**成立，对**旧库升级**不成立。

**建议**：加一个 `sql/migrate_v2.sql`（先备份），例如：

```sql
ALTER TABLE gacha_logs
    ADD COLUMN session_id VARCHAR(36) NOT NULL DEFAULT 'legacy' AFTER pull_time;

-- 如果旧表没有 id（已有主键时不要重复加）：
ALTER TABLE gacha_logs
    ADD COLUMN id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST;

-- 如果旧表没有 pull_type：
ALTER TABLE gacha_logs
    ADD COLUMN pull_type VARCHAR(8) NOT NULL DEFAULT '单抽' AFTER pull_index;
```

并在 README 里区分“新库初始化”和“旧库升级”。如果旧数据不重要，最简单的方案是 `DROP TABLE gacha_logs` 后重新执行 `schema.sql`，但一定要先备份。

---

## 四、当前 P2（应该修）

### P2-1 `self_analysis.py` 把模拟数据混进“自己的抽卡分析”

**位置**：`src/data_analytics/self_analysis.py:19`

```python
df = pd.read_sql("SELECT * FROM gacha_logs", engine)
```

看板已经有“交互实战数据 / 10万模拟数据”的切换（`web_dashboard.py:23-32`），但 `self_analysis.py` 仍然读全表。只要跑过一次 `--sim 100000`，这个脚本的“总抽卡次数 / 出金率 / 平均水位”就会被 10 万条模拟数据主导，和文件名 `self_analysis` 的语义不符。

**建议**：

```python
df = pd.read_sql(
    "SELECT * FROM gacha_logs "
    "WHERE pull_type != '模拟' "
    "ORDER BY pull_time, id",
    engine,
)
```

如果确实想两种都看，加一个命令行参数或 `source` 变量，而不是默认混在一起。

---

### P2-2 `--sim 0` / 负数没有校验

**位置**：`src/main.py:119-128`、`src/main.py:82-83`

```python
if len(sys.argv) > 2 and sys.argv[1] == "--sim":
    sim_count = int(sys.argv[2])
    bulk_simulate(sim_count)
```

`bulk_simulate(0)` 会走到：

```python
print(f"综合出金率：{(total_golds/n)*100:.2f}% ...")   # 0 / 0
```

直接 `ZeroDivisionError`。`--sim -5` 不会崩，但会打印“模拟 -5 抽”的无意义报告；`python src/main.py --sim` 不带数字时，`len(sys.argv) > 2` 为假，会直接进入交互模式，用户以为在跑模拟，实际在等输入。

**建议**：

```python
if len(sys.argv) >= 2 and sys.argv[1] == "--sim":
    if len(sys.argv) != 3:
        print("用法：python src/main.py --sim 100000")
        db.close()
        sys.exit(1)
    try:
        sim_count = int(sys.argv[2])
    except ValueError:
        print("⚠️ 模拟次数必须是整数，例如：python src/main.py --sim 100000")
        db.close()
        sys.exit(1)
    if sim_count <= 0:
        print("⚠️ 模拟次数必须是正整数。")
        db.close()
        sys.exit(1)
    bulk_simulate(sim_count)
    db.close()
    sys.exit(0)
```

`bulk_simulate()` 内部也建议加一句 `if n <= 0: raise ValueError(...)`，防止以后从别处调用。

---

### P2-3 `global_pull_index` 并不是全局的

**位置**：`src/main.py:110-113`、`main.py:173,243`

```python
global_pull_index = 0
pity_counter, is_guaranteed = load_progress(cursor)
```

`load_progress()` 只恢复了 `pity_counter` 和 `is_guaranteed`，没有恢复 `global_pull_index`。所以每次重启后，`pull_index` 又从 1 开始：

- 第一次运行：`pull_index = 1, 2, 3 ...`
- 重启后：`pull_index = 1, 2, 3 ...`（和上一轮重复）

如果 `pull_index` 只是“本次会话内的第几抽”，这没问题；但提交信息里写的是“全局索引”，`pull_index` 这个命名也容易让人以为是全局的，就名不副实了。以后如果用 `pull_index` 算 UP 间隔或做窗口函数，会直接出错。

**两种修法，选一种并统一注释**：

1. 真全局：启动时恢复
   ```python
   cursor.execute("SELECT COUNT(*) FROM gacha_logs WHERE pull_type != '模拟'")
   global_pull_index = cursor.fetchone()[0]
   ```
2. 只做会话内序号：把列名/注释改成 `session_pull_index`，全局排序统一用自增 `id`（现在的查询已经是 `ORDER BY id`，`id` 才是可靠的全局顺序）。

我更推荐第 2 种：`id` 已经唯一且单调，`pull_index` 保留“本会话第几抽”的语义，含义更清楚。

---

### P2-4 多次 `--sim` 会把数据累加成“全部模拟数据”

**位置**：`src/web_dashboard.py:28-32`、`src/data_analytics/local_analysis.py:33`

```python
query = "SELECT * FROM gacha_logs WHERE pull_type = '模拟'"
```

`session_id` 已经写进表里，但这两个查询都没有用它。跑两次 `--sim 100000` 后：

- 看板上的“10万模拟数据”实际是 20 万条；
- `local_analysis.py` 的标题“10万次模拟”也不再准确；
- 两次模拟的分布混在一起做卡方，虽然统计上未必错，但和“这次模拟的验证”不是一回事。

**建议**：默认只取最近一次模拟：

```sql
SELECT *
FROM gacha_logs
WHERE pull_type = '模拟'
  AND session_id = (
      SELECT session_id
      FROM gacha_logs
      WHERE pull_type = '模拟'
      ORDER BY id DESC
      LIMIT 1
  )
ORDER BY id
```

或者在看板加一个 `session_id` 下拉框；至少要给用户“全部 / 最近一次”的选择，而不是默默累加。

---

### P2-5 看板和 `self_analysis.py` 的查询没有 `ORDER BY`

**位置**：`src/web_dashboard.py:29-32,103`、`src/data_analytics/self_analysis.py:19,52`

```python
df = pd.read_sql(query, engine)
...
st.dataframe(df.tail(10)[...])
...
plt.plot(range(1, len(gold_df) + 1), gold_df['pity_value'])
```

SQL 不保证返回顺序。`df.tail(10)` 不一定是“最近 10 条”，折线图的第 1 个金也不一定是时间上的第 1 个金。`web_dashboard.py:65-70` 修了横坐标的**数值**，但没有修**顺序**。

**建议**：查询统一加 `ORDER BY pull_time, id`（`id` 是自增主键，能处理同一秒的并列）。`local_analysis.py` 只做直方图/聚合，顺序无所谓，可以不加。

---

### P2-6 `gacha_queries.sql` 仍然是旧版 `pulls` schema

**位置**：`src/data_analytics/gacha_queries.sql:3,29,59,68`

这个文件开头还写着：

```sql
-- 数据来源：star_rail_gacha.py 导出的 SQLite 表 pulls
```

查询用的是 `pulls` / `rarity` / `pity_before` / `pull_id`，而当前 MySQL schema 是 `gacha_logs` / `is_gold` / `pity_value` / `pull_index` / `id`。直接执行会报 `Table 'star_rail_db.pulls' doesn't exist`；即使改表名，`rarity`、`pity_before` 这些列也不存在。

更关键的是，**新 schema 只记录 5 星结果**，没有 4 星/3 星信息，所以旧文件里的“四星数 / 三星数”查询无法平移。

**建议**：二选一：

- 重写成 `gacha_logs` 版本，只保留 5 星能做的统计：
  ```sql
  SELECT COUNT(*) AS 总抽数,
         SUM(is_gold = 1) AS 五星数,
         ROUND(AVG(is_gold), 4) AS 出金率
  FROM gacha_logs
  WHERE pull_type != '模拟';

  SELECT AVG(pity_value) AS 平均出金抽数
  FROM gacha_logs
  WHERE is_gold = 1 AND pull_type != '模拟';
  ```
  UP 间隔用 `LAG(id) OVER (ORDER BY id)`；
- 或者把这个文件移到 `src/archive/`，并注明“旧版 SQLite schema 示例，不适用于当前 MySQL”。

---

### P2-7 `bulk_simulate` 的“平均出金水位”公式不精确

**位置**：`src/main.py:83`

```python
avg_pity = (n / total_golds) if total_golds > 0 else 0
```

`n / total_golds` 把“模拟结束时还没出金的当前水位”也算进了分母，正确写法是只对出金时的 `pity` 求平均：

```python
avg_pity = (
    sum(record[3] for record in records if record[4]) / total_golds
    if total_golds else 0
)
```

或者用 `(n - pity) / total_golds`。100k 抽时差值通常只有 0.01~0.05 抽，不致命；但如果以后跑小样本（比如 1,000 抽），偏差会明显。数据库里 `is_gold=1` 的 `pity_value` 平均值才是准的。

---

### P2-8 软保底线仍然 73 / 74 混用

**位置**：`src/web_dashboard.py:77`、`src/data_analytics/self_analysis.py:56`、`src/data_analytics/local_analysis.py:124`

实际概率从**第 74 抽**开始跳变（第 73 抽还是 0.6%）。看板和 `self_analysis.py` 画的是 73，`local_analysis.py` 画的是 74。建议统一为 74，并把注释写成“第 74 抽起进入软保底”；如果想保留 73，就标注“73 抽后开始提升”，不要让它看起来像概率跳变点。

---

## 五、仍然存在的风格问题

| 位置 | 现状 | 建议 |
|---|---|---|
| `src/main.py:168-229` 与 `231-304` | 单抽、十连各写一遍概率、出金、歪卡、入库，约 120 行重复 | 抽 `five_star_rate(pity)` + `pull_once(pity, guaranteed)`，十连循环调用 |
| `src/main.py:184,254` | `random.randint(1,1000)/1000` | `random.random()` |
| `src/main.py:206,277` | `random.choice([True, False])` | `random.random() < UP_RATE` |
| `src/main.py:235` | 十连先 `total_pulls += 10`，中途异常会多记 | 每抽成功入库后累加，或统计以 DB 为准 |
| `src/main.py:28-30` + `config.py:6` | `autocommit=True` 又 `commit()` / `rollback()`，rollback 实际无效 | 二选一 |
| `src/main.py:19,322` | `exit()` / 正常退出不 `db.close()` | `sys.exit(1)`；`try/finally` 关闭 |
| `src/main.py:166` | `choice` 没 `.strip()` | `input(...).strip()` |
| `src/main.py:271,279,286` | `print(f"\n\t\033[1;3;33m", end="")`，f-string 无占位符 | 去掉 `f`，`end=` 前补空格 |
| `src/main.py:7` | `sys.path.append` 改路径 | 包化或 `pathlib` 显式加载 |
| `src/main.py` 全局 | 无 `main()` / `if __name__ == "__main__"`，`import` 就连库并进入交互 | 收进 `main()`，逻辑抽到可测试模块 |
| `src/web_dashboard.py:88` | `value_counts().reset_index()` 依赖 pandas 版本 | `value_counts().rename_axis("is_up").reset_index(name="count")` |
| `src/web_dashboard.py:80,98,103` | `use_container_width=True` 是旧写法 | 新版 Streamlit 可改 `width="stretch"`（可选） |
| `src/data_analytics/self_analysis.py:26` | `exit()` | `sys.exit(0)` |
| `src/data_analytics/self_analysis.py:66` | `plt.savefig("gacha_plot.png")` 写到 CWD | 用 `Path(__file__).parent / "gacha_plot.png"` 或 `data/` |
| `requirements.txt` | 依赖未锁版本，且缺 `scipy` / `numpy` | 见 P1-1 |
| `README.md:7-11` | 没写 `--sim` 和两个分析脚本的用法 | 补三行：生成模拟数据、跑 `local_analysis.py`、跑 `self_analysis.py` |
| `src/web_dashboard.py:26` | `ttl=300`，新抽卡最多 5 分钟后才出现在看板 | 改 10~30 秒，或加一个“刷新数据”按钮 |
| `sql/schema.sql:13` | 只有 `session_id` / `pull_time` 索引 | 看板按 `pull_type` 过滤 10 万行，建议加 `INDEX idx_type (pull_type)` |

---

## 六、建议修复顺序

1. **P1-5**：先确认你本机 DB 是不是旧表；如果是，先备份并迁移，否则新代码的所有 INSERT 都会失败。
2. **P1-1**：补 `scipy` / `numpy` 到 `requirements.txt`（否则别人 clone 下来第一步就跑不起来）。
3. **P1-2**：`local_analysis.py` 加空数据/无出金保护。
4. **P1-3 / P1-4**：修卡方分组，90 抽组移出检验或合并；重写结论文案。
5. **P2-1（self_analysis）**：加 `pull_type != '模拟'` 过滤，避免数据污染。
6. **P2-2 / P2-3**：`--sim` 参数校验、`global_pull_index` 语义统一。
7. **P2-4 / P2-5**：模拟 session 过滤、查询 `ORDER BY`。
8. **P2-6**：`gacha_queries.sql` 重写或归档。
9. **P3**：抽 `GachaEngine`、补概率单测；这一步做完，单抽/十连重复和很多状态问题会自然消失。

---

## 七、验证记录

- `python -m py_compile src/main.py src/web_dashboard.py src/data_analytics/self_analysis.py src/data_analytics/local_analysis.py`：通过。
- 按当前概率表跑 100,000 抽：1,600 个金，平均 `62.454` 抽/金；理论均值 `62.297`，吻合。
- 卡方复算：当前分组 `[0,73,89,90]` 的观测为 `[552, 1048, 0]`，p=`0.679`；正确分组 `[0.5,73.5,89.5,90.5]` 的观测为 `[555, 1045, 0]`，p=`0.770`。两者这次都不显著，但分组边界错误、90 抽组期望频数 `0.0001 < 5`，检验设计不成立。
- MySQL 不可连接，未做 `main.py` / 看板的端到端运行；`load_progress()`、`--sim` 的结论基于代码路径推断。

---

## 附录：安全备注

- 当前**源代码**文件里已经不再硬编码密码；`config.py` 被 `.gitignore` 忽略，`config.example.py` 是占位符，这部分做得好。
- `docs/CODE_REVIEW.md:191`（v1 报告，已随 `7f7f470` 入库）原本在“P1-5”那一行里写着密码明文；本次审查已顺手把该行改成打码版本。如果你不想改动这个历史文件，可以回退，但公开仓库里建议保留打码。
- 另外，`git log -S` 仍能在历史提交里找到旧密码（`12e1742` 引入，`7f7f470` 移除）。要彻底清除需要重写 git 历史（`git filter-repo`），代价较高；至少先换密码，别在别处复用。
- `docs/CODE_REVIEW.md` 是 v1，已在 `7f7f470` 入库；其中“没有 schema”“密码硬编码”等条目已经过时，建议在文首加一句“历史版本，最新见 v2”，避免后来的读者误用。

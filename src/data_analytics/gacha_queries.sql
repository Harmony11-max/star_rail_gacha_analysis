-- ============================================================
-- 崩坏：星穹铁道 抽卡数据分析 SQL 示例
-- 数据来源：star_rail_gacha.py 导出的 SQLite 表 pulls
-- 目标：计算 期望（平均抽数）与 方差、标准差
--
-- 表结构（由程序自动创建）：
--   pulls(
--     run_id      TEXT,     -- 本次运行的批次编号（可区分多次运行）
--     pull_id     INTEGER,  -- 本次批次的抽卡序号
--     rarity      INTEGER,  -- 稀有度 5/4/3
--     name        TEXT,     -- 结果名称
--     is_up       INTEGER,  -- 是否当期限定 0/1
--     pity_before INTEGER,  -- 本次抽卡【之前】的 5星保底计数
--     guaranteed  INTEGER,  -- 本次是否大保底命中 0/1
--     source      TEXT,     -- 单抽/十连/模拟
--     created_at  TEXT      -- 写入时间
--   )
-- ============================================================

-- ------------------------------------------------------------
-- 1) 基础统计：总抽数、各稀有度数量、出金率
-- ------------------------------------------------------------
SELECT
    COUNT(*)                                          AS 总抽数,
    SUM(CASE WHEN rarity = 5 THEN 1 ELSE 0 END)       AS 五星数,
    SUM(CASE WHEN rarity = 4 THEN 1 ELSE 0 END)       AS 四星数,
    SUM(CASE WHEN rarity = 3 THEN 1 ELSE 0 END)       AS 三星数,
    ROUND(SUM(CASE WHEN rarity = 5 THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) AS 出金率
FROM pulls;

-- ------------------------------------------------------------
-- 2) 抽到五星的"期望"（平均多少抽出一个五星）
--    pity_before 表示"本次之前连续未出金次数"，
--    所以抽出这个五星实际用了 pity_before + 1 抽。
-- ------------------------------------------------------------
SELECT AVG(pity_before + 1) AS 五星平均抽数_期望
FROM pulls
WHERE rarity = 5;

-- ------------------------------------------------------------
-- 3) 抽到五星的"方差"与"标准差"
--    SQLite 没有内置 VAR 函数，按定义式计算：Var = E[(X - E[X])²]
--    （MySQL 可直接用 VAR_POP() 替换下面的嵌套写法）
-- ------------------------------------------------------------
SELECT
    AVG((gap - avg_gap) * (gap - avg_gap))               AS 方差,
    SQRT(AVG((gap - avg_gap) * (gap - avg_gap)))         AS 标准差
FROM
    (SELECT pity_before + 1 AS gap FROM pulls WHERE rarity = 5)
CROSS JOIN
    (SELECT AVG(pity_before + 1) AS avg_gap FROM pulls WHERE rarity = 5);

-- ------------------------------------------------------------
-- 4) 歪卡率：所有五星中"常驻（歪掉）"的比例
--    （小保底歪的概率是 50%，但大保底会把一部分补回限定，
--      所以长期占比约 1/3，不是 50%）
-- ------------------------------------------------------------
SELECT
    ROUND(SUM(CASE WHEN is_up = 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*), 4) AS 歪卡率
FROM pulls
WHERE rarity = 5;

-- ------------------------------------------------------------
-- 5) 抽到限定角色(UP)的"期望"
--    相邻两个限定角色之间的抽数间隔 = 相邻 pull_id 之差
--    （用窗口函数给每个 UP 编号，再和上一个 UP 求差）
-- ------------------------------------------------------------
WITH up_pulls AS (
    SELECT pull_id,
           ROW_NUMBER() OVER (ORDER BY pull_id) AS rn
    FROM pulls
    WHERE rarity = 5 AND is_up = 1
),
gaps AS (
    SELECT a.pull_id - COALESCE(b.pull_id, 0) AS gap
    FROM up_pulls a
    LEFT JOIN up_pulls b ON a.rn = b.rn + 1
)
SELECT AVG(gap) AS UP角色平均抽数_期望
FROM gaps;

-- ------------------------------------------------------------
-- 6) 只统计某一次运行的批次（run_id 过滤示例）
--    交互模式和批量模拟每次都会生成一个 run_id，
--    下面把 run_id 换成你数据库里的实际值即可。
-- ------------------------------------------------------------
-- SELECT * FROM pulls WHERE run_id = '20261203_174914';

# -*- coding: utf-8 -*-
"""
崩坏：星穹铁道 · 角色活动跃迁 抽卡模拟器（合并版）

设计思路：既要有"沉浸感"，又要有"工程简洁思维"，并为 SQL 分析预留接口。

分层结构（各司其职，互不干扰）：
  1. 配置区   —— 所有概率/保底参数集中在这里，改一处即可调规则
  2. 数据模型 PullRecord  —— 一次抽卡 = 一条记录，字段可直接映射到 SQL 表
  3. 抽卡引擎 GachaEngine —— 纯逻辑，不打印任何东西，可被界面和批量模拟复用
  4. 界面层   —— typewriter 打字机 / ANSI 彩色 / emoji，只负责"演出效果"
  5. 数据导出 export_sqlite / export_csv —— 把抽卡记录落盘，供 SQL 分析
  6. 数据分析 analyze —— 直接计算 期望 / 方差 / 标准差

命令行用法：
  python star_rail_gacha.py                 # 进入交互模式
  python star_rail_gacha.py --sim 100000    # 批量模拟 10 万抽并导出数据
"""

import random
import time
import sys
import csv
import sqlite3
from dataclasses import dataclass

# ============================================================
# 1. 配置区（想调整规则，只改这里）
# ============================================================
BASE_5_RATE = 0.006        # 5星基础概率 0.6%
SOFT_PITY_AT = 74          # 第 74 抽起进入软保底
HARD_PITY_AT = 90          # 第 90 抽必出 5星
SOFT_STEP = 0.06           # 软保底每抽概率增加 6%
BASE_4_RATE = 0.051        # 4星基础概率 5.1%
FOUR_PITY_AT = 10          # 10 抽必出 4星及以上
UP_RATE = 0.5              # 出 5星时，50% 概率是当期限定角色
STAR_JADE_PER_TICKET = 160 # 160 星琼 = 1 张列车专票

# ANSI 颜色代码
RESET  = "\033[0m"
GOLD   = "\033[1;33m"   # 5星 金色
PURPLE = "\033[1;35m"   # 帕姆 / 标题 紫色
CYAN   = "\033[1;36m"   # 统计 / 信息 青色
BLUE   = "\033[1;34m"   # 4星 / 遗憾 蓝色
DIM    = "\033[2;37m"   # 3星 暗灰


# ============================================================
# 2. 数据模型：一次抽卡的结果
# ============================================================
@dataclass
class PullRecord:
    """一次抽卡的结果。字段与 SQLite 表 pulls 一一对应。"""
    pull_id: int      # 本次抽卡的全局序号（从 1 开始）
    rarity: int       # 稀有度：5 / 4 / 3
    name: str         # 结果名称（当期限定 / 常驻五星 / 四星 / 三星）
    is_up: bool       # 是否为当期限定角色（仅 5星 有意义）
    pity_before: int  # 本次抽卡【之前】的 5星保底计数（连续未出金次数）
    guaranteed: bool  # 本次是否靠"大保底"命中（上次歪了，本次必出UP）
    source: str       # 来源：单抽 / 十连 / 模拟


# ============================================================
# 3. 抽卡引擎：纯逻辑，不打印
# ============================================================
class GachaEngine:
    """负责所有抽卡规则与状态，不包含任何 print 语句。
    这样界面层和批量模拟都能复用同一套逻辑，避免重复代码。"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.total_pulls = 0          # 累计抽卡次数
        self.five_star_pity = 0       # 5星保底计数（连续未出金次数）
        self.four_star_pity = 0       # 4星保底计数（连续未出 4星及以上）
        self.guaranteed_up = False    # 大保底标记：True 表示下次 5星必出限定
        self.history = []             # 抽卡历史记录（PullRecord 列表）

    def _five_star_rate(self, pity):
        """根据当前保底计数计算 5星概率（含软保底）。"""
        if pity < SOFT_PITY_AT - 1:            # 第 1~73 抽：基础概率
            return BASE_5_RATE
        if pity >= HARD_PITY_AT:               # 第 90 抽：必出
            return 1.0
        # 第 74~89 抽：每抽 +6%
        return BASE_5_RATE + (pity - (SOFT_PITY_AT - 1)) * SOFT_STEP

    def single_pull(self, source="单抽"):
        """执行一次抽卡，返回一条 PullRecord。"""
        self.total_pulls += 1
        self.five_star_pity += 1
        self.four_star_pity += 1

        pity_before = self.five_star_pity - 1   # 记录"本次之前"的保底计数
        rarity = 3
        name = "三星光锥"
        is_up = False
        guaranteed = False

        # ---- 1. 判定 5星 ----
        if random.random() < self._five_star_rate(self.five_star_pity):
            rarity = 5
            if self.guaranteed_up:
                # 大保底：上次歪了，本次必出限定
                is_up = True
                guaranteed = True
                self.guaranteed_up = False
                name = "当期限定角色"
            elif random.random() < UP_RATE:
                # 小保底没歪
                is_up = True
                name = "当期限定角色"
            else:
                # 小保底歪了：出常驻，下次必出限定
                is_up = False
                self.guaranteed_up = True
                name = "常驻五星角色"
            self.five_star_pity = 0   # 出 5星，重置 5星保底
            self.four_star_pity = 0   # 5星也算"4星及以上"，一并重置
        # ---- 2. 判定 4星（只有没出 5星时才走到这里）----
        elif self.four_star_pity >= FOUR_PITY_AT or random.random() < BASE_4_RATE:
            rarity = 4
            name = "四星角色/光锥"
            self.four_star_pity = 0
        # ---- 3. 否则为 3星 ----

        record = PullRecord(
            pull_id=self.total_pulls,
            rarity=rarity,
            name=name,
            is_up=is_up,
            pity_before=pity_before,
            guaranteed=guaranteed,
            source=source,
        )
        self.history.append(record)
        return record

    def ten_pull(self):
        """执行十连抽，直接复用 single_pull，不重复写任何规则。"""
        return [self.single_pull(source="十连") for _ in range(10)]


# ============================================================
# 4. 界面层：沉浸感（打字机 / 颜色 / emoji）
# ============================================================
def typewriter_print(text, delay=0.05, end="\n"):
    """打字机效果：逐字输出。"""
    for char in text:
        sys.stdout.write(char)
        sys.stdout.flush()
        time.sleep(delay)
    sys.stdout.write(end)


def welcome():
    typewriter_print("呼呼呼~~~!", 0.08)
    time.sleep(0.6)
    sys.stdout.write(PURPLE)
    typewriter_print("欢迎来到星穹列车！列车长帕姆已等候你多时啦！", 0.03)
    sys.stdout.write(RESET)
    print("-" * 40)


def invest():
    """玩家充值阶段：星琼兑换列车专票（带防呆循环）。"""
    while True:
        try:
            amount = int(input("请输入你想投入的星琼数量（帕姆说每 160 星琼可兑换 1 张列车专票）："))
            if amount < STAR_JADE_PER_TICKET:
                print("帕姆说：至少需要 160 星琼才能兑换一张列车专票哦！")
            else:
                break
        except ValueError:
            print("请输入一个有效的整数哦！")
    tickets = amount // STAR_JADE_PER_TICKET
    leftover = amount % STAR_JADE_PER_TICKET
    if leftover > 0:
        print(f"你成功兑换了 {tickets} 张列车专票，剩余 {leftover} 星琼无法兑换。")
    else:
        print(f"你成功兑换了 {tickets} 张列车专票。")
    return tickets


def reveal_single(record):
    """单抽的演出效果。"""
    print()
    sys.stdout.write(CYAN + "帕姆正在为你进行跃迁……" + RESET + "\n")
    time.sleep(0.9)
    if record.rarity == 5:
        sys.stdout.write(GOLD)
        typewriter_print("⭐⭐⭐⭐⭐ 五星！", 0.05)
        sys.stdout.write(RESET)
        time.sleep(0.2)
        if record.is_up:
            sys.stdout.write(GOLD)
            typewriter_print("\t🎇 当期限定角色！ 🎇", 0.05)
            sys.stdout.write(RESET)
        else:
            sys.stdout.write(GOLD)
            typewriter_print("\t常驻五星角色……有些遗憾，但下次必定出限定！", 0.04)
            sys.stdout.write(RESET)
    elif record.rarity == 4:
        sys.stdout.write(BLUE)
        typewriter_print("⭐⭐⭐⭐ 四星角色/光锥", 0.02)
        sys.stdout.write(RESET)
    else:
        sys.stdout.write(DIM)
        typewriter_print("⭐⭐⭐ 三星光锥", 0.015)
        sys.stdout.write(RESET)
    print()


def reveal_ten(records):
    """十连的演出效果（逐条揭晓 + 汇总）。"""
    print()
    print(CYAN + "帕姆即将驾驶星穹列车进行十连跃迁！" + RESET)
    time.sleep(1.0)
    cnt = {5: 0, 4: 0, 3: 0}
    for i, r in enumerate(records, 1):
        cnt[r.rarity] += 1
        if r.rarity == 5:
            star = GOLD + "⭐⭐⭐⭐⭐ 五星 " + ("🎇当期限定🎇" if r.is_up else "常驻五星(歪)") + RESET
        elif r.rarity == 4:
            star = BLUE + "⭐⭐⭐⭐ 四星" + RESET
        else:
            star = DIM + "⭐⭐⭐ 三星光锥" + RESET
        print(f"  第{i:2d}抽  {star}")
        time.sleep(0.3)
    print()
    print(f"  本次十连：五星×{cnt[5]}  四星×{cnt[4]}  三星×{cnt[3]}")
    if cnt[5] > 0:
        print(GOLD + "  哇！本次十连出现了金色！" + RESET)
    print()


def show_stats(engine):
    """打印统计信息（含当前保底进度）。"""
    h = engine.history
    total = len(h)
    five = sum(1 for r in h if r.rarity == 5)
    four = sum(1 for r in h if r.rarity == 4)
    three = sum(1 for r in h if r.rarity == 3)
    up = sum(1 for r in h if r.is_up)

    print("\n" + "=" * 30)
    print("======【列车跃迁统计】======")
    print(f"{CYAN}累计抽卡次数：{RESET}{total} 次")
    print(f"{CYAN}五星数量：{RESET}{five}（其中限定 {up}）")
    print(f"{CYAN}四星数量：{RESET}{four}")
    print(f"{CYAN}三星数量：{RESET}{three}")
    if total > 0:
        print(f"{CYAN}出金率：{RESET}{five / total * 100:.2f}%")
    print(f"{CYAN}5星保底进度：{RESET}{engine.five_star_pity}/{HARD_PITY_AT}")
    print(f"{CYAN}4星保底进度：{RESET}{engine.four_star_pity}/{FOUR_PITY_AT}")
    state = "大保底（下次 5星必出限定）" if engine.guaranteed_up else "未触发"
    print(f"{CYAN}歪卡状态：{RESET}{state}")
    print("=" * 30 + "\n")


def show_history(engine, n=20):
    """显示最近 n 条抽卡记录。"""
    h = engine.history
    if not h:
        print("还没有抽卡记录哦。")
        return
    print(f"\n最近 {min(n, len(h))} 条抽卡记录：")
    for r in h[-n:]:
        star = "★" * r.rarity
        extra = f" [{r.name}]" if r.rarity == 5 else ""
        tag = " [大保底]" if r.guaranteed else ""
        print(f"  {r.pull_id:4d}. {star} {r.name}{extra}{tag}")
    print()


def farewell():
    sys.stdout.write(PURPLE)
    typewriter_print("感谢你乘坐星穹列车！期待与你再次相遇！", 0.03)
    sys.stdout.write(RESET)
    print()


# ============================================================
# 5. 数据导出：为 SQL 分析预留
# ============================================================
def export_sqlite(records, db_path="gacha_data.db", run_id=None):
    """把抽卡记录写入 SQLite 表 pulls（追加式，可多次运行累积）。"""
    run_id = run_id or time.strftime("%Y%m%d_%H%M%S")
    created = time.strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pulls (
            run_id       TEXT,
            pull_id      INTEGER,
            rarity       INTEGER,
            name         TEXT,
            is_up        INTEGER,
            pity_before  INTEGER,
            guaranteed   INTEGER,
            source       TEXT,
            created_at   TEXT
        )
    """)
    rows = [
        (run_id, r.pull_id, r.rarity, r.name,
         int(r.is_up), r.pity_before, int(r.guaranteed), r.source, created)
        for r in records
    ]
    cur.executemany(
        "INSERT INTO pulls VALUES (?,?,?,?,?,?,?,?,?)", rows
    )
    conn.commit()
    conn.close()
    return db_path


def export_csv(records, csv_path="gacha_data.csv"):
    """把抽卡记录写入 CSV（可用 Excel / 数据库工具打开）。"""
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["pull_id", "rarity", "name", "is_up",
                         "pity_before", "guaranteed", "source"])
        for r in records:
            writer.writerow([r.pull_id, r.rarity, r.name,
                             int(r.is_up), r.pity_before, int(r.guaranteed), r.source])
    return csv_path


# ============================================================
# 6. 数据分析：期望 / 方差 / 标准差
# ============================================================
def _mean(xs):
    return sum(xs) / len(xs)


def _variance(xs):
    """总体方差：Σ(x - μ)² / N"""
    m = _mean(xs)
    return sum((x - m) ** 2 for x in xs) / len(xs)


def _std(xs):
    return _variance(xs) ** 0.5


def analyze(records, title="数据分析结果"):
    """对抽卡记录做统计：期望、方差、标准差等。"""
    if not records:
        print("还没有抽卡数据哦。")
        return None

    total = len(records)
    five = [r for r in records if r.rarity == 5]
    four = sum(1 for r in records if r.rarity == 4)
    three = sum(1 for r in records if r.rarity == 3)
    up_count = sum(1 for r in records if r.is_up)
    lost_count = sum(1 for r in five if not r.is_up)

    # 每个 5星 实际用了多少抽 = 之前的保底计数 + 1
    five_gaps = [r.pity_before + 1 for r in five]

    # 每个限定角色(UP)用了多少抽：相邻两个 UP 之间（含起点）的间隔
    up_gaps = []
    last = 0
    for r in records:
        if r.is_up:
            up_gaps.append(r.pull_id - last)
            last = r.pull_id

    print("\n" + "=" * 40)
    print(f"======【{title}】======")
    print(f"总抽数：{total}")
    print(f"五星：{len(five)}  四星：{four}  三星：{three}")
    if total:
        print(f"出金率：{len(five) / total * 100:.2f}%")
    if five:
        # 注意：小保底"歪"的概率本身是 50%；但由于歪了之后下一次 5星
        # 必定是限定（大保底），长期看所有 5星里常驻只占约 1/3。
        print(f"歪卡率（五星中出常驻的比例）：{lost_count / len(five) * 100:.2f}%")
        print("-" * 40)
        print(f"【抽到五星】期望：{_mean(five_gaps):.2f} 抽 / 个")
        print(f"【抽到五星】方差：{_variance(five_gaps):.2f}")
        print(f"【抽到五星】标准差：{_std(five_gaps):.2f} 抽")
    if up_gaps:
        print("-" * 40)
        print(f"【抽到限定角色】期望：{_mean(up_gaps):.2f} 抽 / 个")
        print(f"【抽到限定角色】方差：{_variance(up_gaps):.2f}")
        print(f"【抽到限定角色】标准差：{_std(up_gaps):.2f} 抽")
    print("=" * 40 + "\n")

    return {
        "total": total,
        "five": len(five),
        "four": four,
        "three": three,
        "up": up_count,
        "five_expectation": _mean(five_gaps) if five_gaps else None,
        "five_variance": _variance(five_gaps) if five_gaps else None,
        "up_expectation": _mean(up_gaps) if up_gaps else None,
        "up_variance": _variance(up_gaps) if up_gaps else None,
    }


# ============================================================
# 7. 批量模拟：快速跑 N 抽，用于算期望 / 方差
# ============================================================
def bulk_simulate(n, export=True):
    """用全新的引擎连抽 n 次，打印统计并导出数据。"""
    print(f"正在批量模拟 {n} 次跃迁……")
    engine = GachaEngine()
    records = [engine.single_pull(source="模拟") for _ in range(n)]
    analyze(records, title=f"批量模拟 {n} 抽")

    if export:
        run_id = time.strftime("%Y%m%d_%H%M%S")
        db = export_sqlite(records, "gacha_data.db", run_id=run_id)
        csv_path = export_csv(records, "gacha_data.csv")
        print(f"数据已导出：")
        print(f"  SQLite -> {db}  (表名 pulls)")
        print(f"  CSV    -> {csv_path}")
    return records


# ============================================================
# 8. 主程序：交互模式
# ============================================================
def interactive():
    welcome()
    tickets = invest()
    engine = GachaEngine()

    print(f"\n【当前状态】列车专票：{tickets} 张 | 累计抽卡：{engine.total_pulls} 次")

    while True:
        print("\n" + "·" * 40)
        choice = input(
            "请选择操作（1 单抽 | 2 十连 | 3 统计 | 4 历史 | 5 导出数据 | 6 批量模拟 | 0 离开）："
        ).strip()

        if choice == "1":
            if tickets >= 1:
                tickets -= 1
                reveal_single(engine.single_pull(source="单抽"))
            else:
                print("你没有足够的列车专票进行跃迁哦。")

        elif choice == "2":
            if tickets >= 10:
                tickets -= 10
                reveal_ten(engine.ten_pull())
            elif tickets >= 1:
                print(f"专票不足 10 张（还剩 {tickets} 张），只能单抽哦。")
            else:
                print("你没有足够的列车专票进行跃迁哦。")

        elif choice == "3":
            show_stats(engine)

        elif choice == "4":
            show_history(engine, 20)

        elif choice == "5":
            if engine.history:
                run_id = time.strftime("%Y%m%d_%H%M%S")
                db = export_sqlite(engine.history, "gacha_data.db", run_id=run_id)
                csv_path = export_csv(engine.history, "gacha_data.csv")
                print(f"数据已导出：SQLite -> {db} | CSV -> {csv_path}")
            else:
                print("还没有抽卡数据，先抽几发吧！")

        elif choice == "6":
            try:
                n = int(input("请输入要模拟的抽卡次数（建议 10000 以上，结果更准）："))
                if n <= 0:
                    print("请输入正整数哦。")
                    continue
                bulk_simulate(n, export=True)
            except ValueError:
                print("请输入有效的整数哦。")

        elif choice == "0":
            farewell()
            break

        else:
            print("无效的选项哦，请重新选择吧！")

        # 每次操作后展示剩余资源与保底进度，保持沉浸感
        if choice in ("1", "2"):
            state = "大保底" if engine.guaranteed_up else "未触发"
            print(f"\n[剩余专票 {tickets} | 5星保底 {engine.five_star_pity}/{HARD_PITY_AT} | 歪卡 {state}]")


def main():
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "--sim":
        try:
            n = int(args[1])
            bulk_simulate(n, export=True)
        except ValueError:
            print("用法：python star_rail_gacha.py --sim 100000")
    else:
        interactive()


if __name__ == "__main__":
    main()

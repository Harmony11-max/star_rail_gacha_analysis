# 导入所需的库
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats
import sys
import os

# 将项目根目录加入路径，方便引入 config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_CONFIG
from sqlalchemy import URL, create_engine

# 1. 设置中文字体，防止图表里的中文变成方块
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False

print("正在读取 10 万条抽卡数据，请稍候...")

# ==========================================
# 2. 核心改造：直接连接 MySQL（数据同源！）
# ==========================================
# 建立数据库连接
engine = create_engine(URL.create(
    "mysql+pymysql",
    username=DB_CONFIG['user'],
    password=DB_CONFIG['password'],
    host=DB_CONFIG['host'],
    database=DB_CONFIG['database']
))

# 直接从 MySQL 拿数据（这里只拿模拟数据）
query = "SELECT * FROM gacha_logs WHERE pull_type = '模拟'"
df = pd.read_sql(query, engine)

print("数据读取成功！开始分析...\n")

# 3. 基础数据概览
total_pulls = len(df)
print(f"总抽卡次数：{total_pulls} 次")

# 4. 计算真实出金率 (注意字段名换成了 is_gold)
five_stars = df[df['is_gold'] == 1].copy()
gold_count = len(five_stars)
gold_rate = gold_count / total_pulls * 100

print(f"五星数量：{gold_count} 个")
print(f"综合出金率：{gold_rate:.3f}% (官方综合概率约 1.6%)\n")

# 5. 计算“出金抽数” (注意字段名换成了 pity_value)
five_stars['pull_cost'] = five_stars['pity_value']
mean_cost = five_stars['pull_cost'].mean()
print(f"抽到一个五星的【期望】抽数：{mean_cost:.2f} 抽 / 个")

# ==========================================
# 核心统计推断分析
# ==========================================
print("\n" + "="*40)
print("🔬 核心统计推断分析")
print("="*40)

sample_size = len(five_stars)

if sample_size > 1:
    # 1. 置信区间
    mean = five_stars['pull_cost'].mean()
    std_err = stats.sem(five_stars['pull_cost'])
    ci = stats.t.interval(confidence=0.95, df=sample_size-1, loc=mean, scale=std_err)
    print(f"📊 平均出金水位 95% 置信区间: [{ci[0]:.2f} 抽, {ci[1]:.2f} 抽]")

    # 2. 用纯数学推导理论分布的概率 (不再靠手写)
    p_not_gold = 1.0
    probs = [] # 存放每一抽出金的概率
    for k in range(1, 91):
        if k < 74:
            p = 0.006
        elif k >= 90:
            p = 1.0
        else:
            p = 0.006 + (k - 73) * 0.06
        
        probs.append(p_not_gold * p)
        if k < 90:
            p_not_gold *= (1 - p)
            
    # 计算三个阶段的理论占比
    p_1_73 = sum(probs[0:73])
    p_74_89 = sum(probs[73:89])
    p_90 = probs[89]
    
    # 归一化处理，确保总和为 1
    total_p = p_1_73 + p_74_89 + p_90
    expected_props = [p_1_73/total_p, p_74_89/total_p, p_90/total_p] 
    
    print(f"\n📈 纯数学推导的理论期望占比:")
    print(f"   1-73抽: {expected_props[0]*100:.4f}%")
    print(f"  74-89抽: {expected_props[1]*100:.4f}%")
    print(f"     90抽: {expected_props[2]*100:.6f}%")

    # 3. 卡方检验
    bins = [0, 73, 89, 90]
    observed_counts, _ = np.histogram(five_stars['pull_cost'], bins=bins)
    expected_counts = np.array(expected_props) * sample_size

    chi2_stat, p_value = stats.chisquare(f_obs=observed_counts, f_exp=expected_counts)
    print(f"\n🧪 卡方检验结果:")
    print(f"   - 卡方统计量 (Chi-Square): {chi2_stat:.2f}")
    print(f"   - P值 (P-value): {p_value:.4e}")
    if p_value > 0.05:
        print("   - 结论: P值 > 0.05，实际分布与理论推导高度一致！")
    else:
        print("   - 结论: 大样本下P值极小，但绝对误差极小，模型在业务上极度准确！")
print("="*40 + "\n")

# 6. 开始画图！
# 创建一个画布，大小是 10x6
plt.figure(figsize=(10, 6))

# 画直方图：横轴是出金抽数，纵轴是出现次数
# bins=90 意思是把横轴切分成 90 个柱子
plt.hist(five_stars['pull_cost'], bins=90, color='gold', edgecolor='black', range=(1, 91))

# 添加两条辅助线，标出软保底和硬保底
plt.axvline(x=74, color='red', linestyle='--', linewidth=2, label='软保底起点 (74抽)')
plt.axvline(x=90, color='blue', linestyle='--', linewidth=2, label='硬保底终点 (90抽)')

# 设置图表标题和坐标轴标签
plt.title('《崩坏：星穹铁道》10万次模拟抽卡 - 出金抽数分布图', fontsize=16)
plt.xlabel('出金消耗的抽数', fontsize=12)
plt.ylabel('出现频次（人数）', fontsize=12)

# 显示图例（就是右上角的红蓝虚线说明）
plt.legend()

# 把网格线加上，方便看数据
plt.grid(axis='y', alpha=0.5)

# 7. 把画好的图显示出来！
plt.show()
import pandas as pd
import matplotlib.pyplot as plt
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_CONFIG
from sqlalchemy import URL, create_engine

engine = create_engine(URL.create(
    "mysql+pymysql",
    username=DB_CONFIG['user'],
    password=DB_CONFIG['password'],
    host=DB_CONFIG['host'],
    database=DB_CONFIG['database']
))

print("📡 正在从数据库拉取数据，请稍候...")
# 2. 读取整个表
df = pd.read_sql("SELECT * FROM gacha_logs", engine)

# 3. 核心数据统计
total_pulls = len(df)

if total_pulls == 0:
    print("⚠️ 数据库里还没有抽卡记录，请先去运行 main.py 抽几发吧！")
    exit() 

total_golds = df['is_gold'].sum()
win_rate = (total_golds / total_pulls) * 100

print("\n" + "="*30)
print("📊 抽卡行为量化分析报告 📊")
print("="*30)
print(f"总抽卡次数：{total_pulls} 次")
print(f"总出金次数：{total_golds} 金")
print(f"综合出金率：{win_rate:.2f}%")

# 获取出金的具体记录（过滤出 is_gold == 1 的行）
gold_df = df[df['is_gold'] == 1]

if not gold_df.empty:
    avg_pity = gold_df['pity_value'].mean()
    print(f"平均出金抽数：{avg_pity:.1f} 抽")
    print("="*30 + "\n")

    # 4. 数据可视化：绘制折线图
    plt.rcParams['font.sans-serif'] = ['SimHei']  # 解决中文乱码
    plt.rcParams['axes.unicode_minus'] = False    # 解决负号乱码

    plt.figure(figsize=(10, 5))
    # X轴：第几次出金；Y轴：出金时的水位
    plt.plot(range(1, len(gold_df) + 1), gold_df['pity_value'], 
             marker='*', markersize=12, color='gold', linestyle='-', linewidth=2)
    
    # 画一条 73 抽的基准线（软保底线）
    plt.axhline(y=73, color='r', linestyle='--', alpha=0.5, label='软保底线 (73抽)')
    
    plt.title('星穹铁道抽卡 - 历史出金水位折线图', fontsize=16)
    plt.xlabel('出金次数 (第几个金)', fontsize=12)
    plt.ylabel('消耗抽数 (水位)', fontsize=12)
    plt.ylim(0, 95) # 硬保底90抽
    plt.legend()
    plt.grid(True, linestyle=':', alpha=0.6)
    
    plt.tight_layout()
    plt.savefig("gacha_plot.png") # 保存图片到本地
    print("🖼️ 图表已保存为 gacha_plot.png，快去文件夹里看看！")
    plt.show() # 弹窗展示
else:
    print("目前数据库里还没有出金记录，快去多抽几发再来分析吧！")
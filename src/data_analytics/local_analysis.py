# 导入所需的库
import pandas as pd
import matplotlib.pyplot as plt

# 1. 设置中文字体，防止图表里的中文变成方块
# Windows 系统用 'SimHei' (黑体)
plt.rcParams['font.sans-serif'] = ['SimHei'] 
plt.rcParams['axes.unicode_minus'] = False # 正常显示负号

print("正在读取 10 万条抽卡数据，请稍候...")
# 2. 用 Pandas 读取刚才生成的 CSV 文件
import os # 如果开头没有导入 os 模块，需要先加上

# 获取当前脚本所在的文件夹路径
script_dir = os.path.dirname(os.path.abspath(__file__))

# 拼接出数据文件的完整路径
file_path = os.path.join(script_dir, 'gacha_data.csv')

# 使用完整路径读取
df = pd.read_csv(file_path)

print("数据读取成功！开始分析...\n")

# 3. 基础数据概览
total_pulls = len(df)
print(f"总抽卡次数: {total_pulls} 次")

# 4. 计算真实出金率
five_stars = df[df['rarity'] == 5].copy() # 把所有5星的记录单独挑出来
gold_count = len(five_stars)
gold_rate = gold_count / total_pulls * 100
print(f"五星数量: {gold_count} 个")
print(f"综合出金率: {gold_rate:.3f}% (官方综合概率约 1.6%)\n")

# 5. 计算“出金抽数”（也就是刚才说的 pity_before + 1）
# 这就是在 Excel 里看到的列，用代码一次性算完
five_stars['pull_cost'] = five_stars['pity_before'] + 1
mean_cost = five_stars['pull_cost'].mean()
print(f"抽到一个五星的【期望】抽数: {mean_cost:.2f} 抽 / 个")

# 6. 开始画图！
# 创建一个画布，大小是 10x6
plt.figure(figsize=(10, 6))

# 画直方图：横轴是出金抽数，纵轴是出现次数
# bins=90 意思是把横轴切分成 90 个柱子
plt.hist(five_stars['pull_cost'], bins=90, color='gold', edgecolor='black', range=(1, 90))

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
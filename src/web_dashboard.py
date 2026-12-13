import streamlit as st
import pandas as pd
import plotly.express as px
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

# 1. 网页基本设置（大标题、宽屏模式）
st.set_page_config(page_title="星穹列车跃迁分析", page_icon="🚂", layout="wide")
st.title("🚂 星穹铁道 - 跃迁数据可视化看板")
st.markdown("基于真实模拟数据，用数据揭示抽卡的奥秘。")
st.divider()
data_source = st.radio("📊 请选择数据源查看", ["交互实战数据", "10万模拟数据"], horizontal=True)

# 2. 数据库连接
@st.cache_data(ttl=300)
def load_data(source):
    if source == "10万模拟数据":
        query = "SELECT * FROM gacha_logs WHERE pull_type = '模拟'"
    else:
        query = "SELECT * FROM gacha_logs WHERE pull_type != '模拟'"
    df = pd.read_sql(query, engine)
    return df

df = load_data(data_source)

if df.empty:
    st.warning("⚠️ 数据库里还没有数据，快去跑几次模拟器吧！")
    st.stop()

# 3. 核心数据指标卡片（Metrics）
total_pulls = len(df)
total_golds = int(df['is_gold'].sum())
win_rate = (total_golds / total_pulls) * 100 if total_pulls > 0 else 0
gold_df = df[df['is_gold'] == 1]
avg_pity = gold_df['pity_value'].mean() if not gold_df.empty else 0

# 用四列布局展示指标
col1, col2, col3, col4 = st.columns(4)
col1.metric("🎯 累计抽卡次数", f"{total_pulls} 抽")
col2.metric("🌟 累计出金次数", f"{total_golds} 金")
col3.metric("📈 综合出金率", f"{win_rate:.2f} %")
col4.metric("🔥 平均出金水位", f"{avg_pity:.1f} 抽" if avg_pity > 0 else "--")

st.divider() # 画一条分割线

# 4. 数据图表展示（两列布局）
left_col, right_col = st.columns(2)

with left_col:
    st.subheader("📉 历史出金水位折线图")
    if not gold_df.empty:
        # 用 Plotly 画带交互的折线图

        gold_plot = gold_df.reset_index(drop=True)
        gold_plot["gold_no"] = gold_plot.index + 1

        fig_line = px.line(
            gold_plot, 
            x="gold_no", # 出金次数
            y="pity_value",      # 水位
            markers=True,
            labels={"x": "出金次数 (第几个金)", "y": "消耗抽数 (水位)"},
            title="每次出金时的保底水位"
        )
        # 加上73抽软保底线和90抽硬保底线
        fig_line.add_hline(y=73, line_dash="dash", line_color="red", annotation_text="软保底(73抽)")
        fig_line.add_hline(y=90, line_dash="dash", line_color="purple", annotation_text="硬保底(90抽)")
        fig_line.update_traces(marker=dict(size=12, color='gold', symbol='star'))
        st.plotly_chart(fig_line, use_container_width=True)
    else:
        st.info("还没有出金记录哦。")

with right_col:
    st.subheader("🍩 UP/常驻 出金占比")
    if not gold_df.empty:
        # 统计歪没歪
        up_counts = gold_df['is_up'].value_counts().reset_index()
        up_counts['is_up'] = up_counts['is_up'].map({1: "UP限定", 0: "常驻歪了", None: "未知"})
        fig_pie = px.pie(
            up_counts, 
            names='is_up', 
            values='count', 
            color='is_up',
            color_discrete_map={"UP限定": "#FFD700", "常驻歪了": "#87CEEB"},
            hole=0.4
        )
        st.plotly_chart(fig_pie, use_container_width=True)

# 5. 最下方展示原始数据表
st.divider()
st.subheader("📄 原始抽卡记录 (最近10条)")
st.dataframe(df.tail(10)[['pull_time', 'pull_type', 'pull_index', 'pity_value', 'is_gold', 'is_up']], use_container_width=True)
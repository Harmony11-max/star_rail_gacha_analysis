# 🚂 星穹铁道抽卡概率模拟与数据可视化分析系统

基于 Python + MySQL + Streamlit 的全栈数据项目，从概率模型模拟到 Web 看板可视化。

## 🚀 快速开始

1. **安装依赖**：`pip install -r requirements.txt`
2. **准备数据库**：登录你的 MySQL（或通过 WSL），执行 `sql/schema.sql` 脚本，自动创建数据库和数据表。
3. **配置环境**：复制根目录下的 `config.example.py` 并重命名为 `config.py`，填入你的 MySQL 密码。
4. **运行抽卡程序**：`python src/main.py`
5. **启动交互式看板**：`streamlit run src/web_dashboard.py`

## 🖼️ 效果展示

### 📊 Web 交互式数据看板
<p align="center">
  <img src="docs/dashboard/dashboard_final_1.png" width="32%" />
  <img src="docs/dashboard/dashboard_final_2.png" width="32%" />
  <img src="docs/dashboard/dashboard_final_3.png" width="32%" />
</p>

### 📈 抽卡水位与概率统计
<p align="center">
  <img src="docs/gacha_trend.png" width="48%" />
  <img src="docs/stats_summary.png" width="48%" />
</p>

*（更多底层排错过程截图与详细统计证据，请参阅 `docs/WSL1_solution` 与 `docs/stats_summary` 文件夹。）*
## 🔧 环境折腾记录（硬核背景）
本项目开发环境特殊（Kirin X90 + HarmonyOS + 虚拟机套娃），在搭建 WSL + MySQL 时踩遍了底层虚拟化限制的坑。完整排错过程已沉淀为技术文档并发表于华为云开发者社区（获官方 HOT 推荐）：
👉 [在 Kirin X90 鸿蒙本上装 WSL + MySQL，嵌套虚拟化不支持避坑指南](docs/WSL1_solution/Kirin-X90_WSL_guide.md)
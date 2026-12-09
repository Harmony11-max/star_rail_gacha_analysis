# 在 Kirin X90 鸿蒙本上装 WSL + MySQL，我踩了三天的坑（完整避坑记录）

**设备**：华为 MateBook Pro（Kirin X90，ARM 架构）+ HarmonyOS 6.1
**目标**：不装双系统，提前搭好「Python + MySQL」数据分析环境
**耗时**：从装第一个软件，到看到 `mysql>` 提示符，整整三天

一句话结论放最前面：**如果你也是在「ARM 鸿蒙本 + 虚拟机跑 Windows」的环境里想装 Linux 环境，直接上 WSL1，别在 WSL2 和虚拟化上死磕。**

---

## 一、我的环境

| 项目 | 配置 |
| --- | --- |
| 宿主机 | 华为 MateBook Pro，Kirin X90（ARM） |
| 系统 | HarmonyOS 6.1 |
| 虚拟机 | 铠大师（Windows），8 核 10G |
| 目标 | WSL（Ubuntu）+ MySQL 8.4 + Python |

> **环境说明**：本文虚拟机里的 Windows 是 x64 兼容环境（非原生 ARM Windows），所以「不依赖 Hyper-V 的 WSL1」可以跑，而「强依赖 Hyper-V 的 WSL2」因为缺少嵌套虚拟化跑不起来。如果你的虚拟机是原生 ARM Windows，本文的 WSL1 方案不适用，请以 WSL2 为准。

## 二、踩坑全记录（按时间线）

**坑 1：`wsl --install` 下载到 49%，连接被重置**

管理员 PowerShell 执行 `wsl --install`，进度卡在 49%，提示「与服务器的连接被重置」。用 `ipconfig` 查到本机 IP（192.168.2.7），再用鸿蒙终端 `ping 192.168.2.7` 验证网络是通的——说明不是网络问题，是微软国外源太慢。改 DNS（114.114.114.114）能缓解，但治标不治本。

**坑 2：`WslRegisterDistribution failed with error: 0x8007019e`**

手动去微软商店装 Ubuntu 也失败，报经典错误 `0x8007019e`——意思是「WSL 可选组件没启用」。解决：

```powershell
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
```

我第一次执行还踩了「错误 740」：权限不够，必须用**管理员身份**运行。

**坑 3：WSL2 内核更新包装不上**

下载 ARM64 版 WSL2 内核更新包，双击安装直接弹「Windows Subsystem for Linux Update Setup Wizard ended prematurely」。到这里开始隐隐觉得不对劲。

**坑 4（核心坑）：`HCS_E_HYPERV_NOT_INSTALLED`**

继续装 Ubuntu，终端甩出关键报错：

```
Wsl/InstallDistro/Service/RegisterDistro/CreateVm/HCS/HCS_E_HYPERV_NOT_INSTALLED
```

意思是 Hyper-V 没装好 / 用不了。查了一圈才搞明白：**铠大师虚拟机底层不支持嵌套虚拟化**，WSL2 强依赖的 Hyper-V（虚拟机平台）在「虚拟机套虚拟机」的环境里根本起不来。换 Oseasy 虚拟机验证，`systeminfo` 里三项全是「否」：

```
虚拟机监视器模式扩展：否
固件中已启用虚拟化：否
二级地址转换：否
```

结论：WSL2 这条路在套娃环境里走不通。

**坑 5：默认源太慢 + MySQL 起不来**

WSL1 装好 Ubuntu 后，默认源速度感人；`sudo apt install mysql-server` 过程中冒出 `invoke-rc.d: unknown initscript`，装完用 systemd 启动也不灵。

## 三、最终可行方案（完整命令）

```bash
# 1. 管理员 PowerShell，启用 WSL 功能
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart

# 2. 直接把默认版本设为 WSL1（关键，绕开 Hyper-V）
wsl --set-default-version 1

# 3. 安装 Ubuntu
wsl --install -d Ubuntu

# 4. 进 Ubuntu 后，换中科大源
sudo sed -i 's@//.*archive.ubuntu.com@//mirrors.ustc.edu.cn@g' /etc/apt/sources.list
sudo apt update

# 5. 装 MySQL 8.4
sudo apt install mysql-server -y

# 6. 用 mysqld_safe 后台启动（WSL1 里 systemd 不好使）
mysqld_safe &
```

到这里链路完整打通：**鸿蒙（宿主机）→ Windows（虚拟机）→ WSL1（Ubuntu）→ MySQL 8.4**。

## 四、踩坑对照表

| 问题 | 解决方案 |
| --- | --- |
| WSL 下载中断 / 连接被重置 | 换网络或改 DNS，或从商店手动触发 |
| 错误 0x8007019e | 管理员身份启用 WSL 功能 |
| 内核更新包安装失败 | 绕开 WSL2，直接降级 WSL1 |
| HCS_E_HYPERV_NOT_INSTALLED | 环境不支持嵌套虚拟化，改用 WSL1 |
| apt 更新慢 | 换国内源（中科大 / 清华 / 阿里） |
| MySQL 无法用 systemd 启动 | 用 mysqld_safe 后台运行 |

## 五、给同款设备同学的建议

1. **只要不是非得用 WSL2 的功能（GPU 直通等），跑 Python / MySQL 直接用 WSL1 就够**，别在虚拟化上耗时间。
2. 虚拟机网络建议用**桥接模式**，并关掉「自动暂停」，否则切回鸿蒙一会儿数据库就断连。
3. **先判断自己虚拟机跑的是 x64 还是 ARM Windows**——这直接决定 WSL1 能不能用，比任何教程都重要。
4. 我一开始照着 AI 教程装 WSL2，AI 也说「零难度、重启两次就行」。但 AI 没考虑到「虚拟机套虚拟机」这个前提。**任何教程都要结合自己的实际环境验证一遍**，报错码和 `systeminfo` 的输出才是最终的裁判。

## 六、写在最后

我是一名准大一新生（北京科技大学 大数据管理与应用），暑假想提前熟悉数据分析环境。这是我第一次写技术记录，过程里确实也是把报错丢给 AI、复制粘贴回车一步步走出来的。如果哪里写得不准确，欢迎评论区指正。

希望这篇能帮到和我在同一款设备上折腾的同学，少踩一点我踩过的坑。

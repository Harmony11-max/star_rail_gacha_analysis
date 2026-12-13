# 引入工具
import random
import time
import sys
import pymysql
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import uuid
SESSION_ID = uuid.uuid4().hex 

from config import DB_CONFIG  # 引入刚刚新建的配置

# ---- 数据库连接 ----
try:
    db = pymysql.connect(**DB_CONFIG) # 使用双星号解包字典
    cursor = db.cursor()
except Exception as e:
    print(f"⚠️ 数据库连接失败: {e}")
    exit() 
    
#  存盘函数

# 存盘函数
def save_to_db(pull_type, pull_index, pity, is_gold, is_up):
    sql = "INSERT INTO gacha_logs (session_id, pull_type, pull_index, pity_value, is_gold, is_up) VALUES (%s, %s, %s, %s, %s, %s)"
    try:
        cursor.execute(sql, (SESSION_ID, pull_type, pull_index, pity, is_gold, is_up))
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"⚠️ 数据落盘失败: {e}")

def save_batch_to_db(records_list):
    """批量存盘：用于 10 万抽模拟"""
    sql = "INSERT INTO gacha_logs (session_id, pull_type, pull_index, pity_value, is_gold, is_up) VALUES (%s, %s, %s, %s, %s, %s)"
    try:
        cursor.executemany(sql, records_list)
        db.commit()
        print(f"✅ 成功批量写入 {len(records_list)} 条抽卡记录！")
    except Exception as e:
        db.rollback()
        print(f"⚠️ 批量落盘失败: {e}")

def bulk_simulate(n):
    """批量蒙特卡洛模拟 n 次抽卡"""
    print(f"🚀 开始蒙特卡洛模拟 {n} 抽，请稍候...")
    
    # 模拟状态
    pity = 0
    guaranteed = False
    total_golds = 0
    records = [] # 存放所有数据
    
    for i in range(n):
        pity += 1
        # 计算概率
        if pity < 73:
            prob = 0.006
        elif pity >= 90:
            prob = 1.00
        else:
            prob = 0.006 + (pity - 73) * 0.06
            
        x = random.randint(1, 1000) / 1000
        
        if x <= prob:
            total_golds += 1
            is_up = True if guaranteed else (random.choice([True, False]))
            guaranteed = not is_up
            records.append((SESSION_ID, "模拟", i+1, pity, True, is_up))
            pity = 0
        else:
            records.append((SESSION_ID, "模拟", i+1, pity, False, None))
            
    # 跑完之后，一次性存入数据库
    save_batch_to_db(records)
    
    # 打印模拟报告
    print("\n" + "="*30)
    print(f"📊 模拟 {n} 抽报告：")
    print(f"总出金数：{total_golds} 金")
    print(f"综合出金率：{(total_golds/n)*100:.2f}% (理论期望约 1.6%)")
    avg_pity = (n / total_golds) if total_golds > 0 else 0
    print(f"平均出金水位：{avg_pity:.2f} 抽 (理论期望约 62.5)")
    print("="*30 + "\n")

def load_progress(cursor):
    """从数据库恢复上一次退出时的水位和大保底状态"""
    cursor.execute("SELECT pity_value, is_gold FROM gacha_logs WHERE pull_type != '模拟' ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    pity = 0 if (not row or row[1]) else row[0]

    cursor.execute("SELECT is_up FROM gacha_logs WHERE is_gold = 1 AND pull_type != '模拟' ORDER BY id DESC LIMIT 1")
    last_gold = cursor.fetchone()
    guaranteed = bool(last_gold and last_gold[0] == 0)
    
    return pity, guaranteed

def typewriter_print(text, delay=0.1):
    for char in text:
        sys.stdout.write(char)
        sys.stdout.flush()
        time.sleep(delay)

# ------加入统计系统和状态变量------
total_investments = 0    # 总投入星琼数
tickets = 0              # 总兑换列车专票数
total_pulls = 0          # 总抽卡次数
total_golds = 0          # 总抽卡出金次数
global_pull_index = 0    # 全局抽卡序号

# 启动时从数据库恢复状态
pity_counter, is_guaranteed = load_progress(cursor)

# 打印提示，让你看到记忆生效了
print(f"\n【系统提示】检测到历史记录：当前垫抽水位：{pity_counter}，大保底状态：{'已触发' if is_guaranteed else '未触发'}")

# 拦截命令行参数，若是模拟模式则直接执行模拟函数并退出
if len(sys.argv) > 2 and sys.argv[1] == "--sim":
    try:
        sim_count = int(sys.argv[2])
        bulk_simulate(sim_count)
        db.close()
        sys.exit() # 跑完直接退出，不进入后面的欢迎语和充值
    except ValueError:
        print("⚠️ 参数错误！用法：python src/main.py --sim 100000")
        db.close()
        sys.exit()

# -----欢迎语-----
typewriter_print("呼呼呼~~~!")
time.sleep(1.25)
typewriter_print("\n\033[1;3;35m欢迎来到星穹列车！列车长帕姆已等候你多时啦！\033[0m")
print("\n"+"-" * 30)


# 玩家充值阶段(防呆循环机制)
while True:
    try:
        total_investments = int(input("请输入你想投入的星琼数量（帕姆说每160星琼可以兑换一张列车专票哦）："))
        if total_investments < 160:
            print("帕姆说：至少需要160星琼才能兑换一张列车专票哦！")
        else:
            break
    except ValueError:
        print("请输入一个有效的整数哦！")

# 玩家兑换列车专票阶段
tickets = total_investments // 160
leftover_investments = total_investments % 160

if leftover_investments > 0:
    print(f"你成功兑换了{tickets}张列车专票，剩余{leftover_investments}星琼无法兑换列车专票。")
else:
    print(f"你成功兑换了{tickets}张列车专票。")


# 先显示当前状态

print(f"\n【当前状态】\n总投入星琼数：{total_investments}|\n总兑换列车专票数：{tickets}|\n累计抽卡次数：{total_pulls}\n累计出金次数：{total_golds}")

# 玩家抽卡主循环阶段

while True:

    choice = input("\n请选择你想进行的操作（1：单抽|2：十连|3：查看统计|4：离开列车\n请输入选项吧（1-4）)：")

    if choice == "1":
        if tickets >= 1:
            tickets -= 1
            total_pulls += 1
            pity_counter += 1  
            global_pull_index += 1  # 全局抽卡序号增加
        
            # 计算当前概率
            if pity_counter < 73:  
                current_probability = 0.006
            elif pity_counter >= 90:
                current_probability = 1.00  
            else:
                current_probability = 0.006 + (pity_counter - 73) * 0.06
            
            # 1. 单抽逻辑
            x = random.randint(1, 1000)/1000
            print("你选择了单抽！\n帕姆即将驾驶星穹列车进行跃迁！ 请稍等...")
            time.sleep(1.2)

            if x <= current_probability:
                # 1. 在重置前保存真实水位
                actual_pity = pity_counter 
                pity_counter = 0  
                total_golds += 1
        
                print("\n\t⭐⭐⭐⭐⭐\033[1;33m恭喜你！抽到了五星角色！\033[0m")

                # 2. 先计算 is_up_status
                is_up_status = None 
                if is_guaranteed:
                    is_up_status = True 
                    print("\033[1;3;33m",end="")
                    typewriter_print("恭喜你！这次抽到了 ")
                    time.sleep(0.3)  
                    print("\n\n\t\t   🎇⭐⭐⭐⭐⭐🎇当期限定角色！\033[0m")    
                    is_guaranteed = False             
                else:
                    if random.choice([True, False]):
                        is_up_status = True 
                        print("\033[1;3;33m",end="")
                        typewriter_print("恭喜你！这次抽到了")
                        time.sleep(0.3)  
                        print("\n\n\t\t   🎇⭐⭐⭐⭐⭐🎇当期限定角色！\033[0m")
                    else:
                        is_up_status = False             
                        print("\033[3;33m",end="")
                        typewriter_print("恭喜你！这次抽到了")
                        time.sleep(0.3)  
                        print("\n\n\t\t   ⭐⭐⭐⭐⭐常驻五星角色，有些遗憾，但下次必定出限定角色哦！\033[0m")
                        is_guaranteed = True  
        
                # 3. 等 is_up_status 有了确定的值，再存库
                save_to_db("单抽", global_pull_index, actual_pity, True, is_up_status)
    
            else:
                # 没出金直接存真实水位（确保这里也没有多余的存库代码）
                save_to_db("单抽", global_pull_index, pity_counter, False, None)
                print("\n\t\033[1;34m有些遗憾，抽卡失败。\033[0m")
        
        else:
            print("你没有足够的列车专票进行跃迁噢。")

    elif choice == "2":
    
        if tickets >= 10:
            tickets -= 10
            total_pulls += 10
            ten_pull_golds = 0      # 统计本次十连抽卡中出金数
            print("你选择了十连！\n帕姆即将驾驶星穹列车进行跃迁！ 请稍等...")
            time.sleep(1.2)
            
            # 2. 十连逻辑
            for i in range(10):
                pity_counter += 1  # 每次抽卡后，保底计数器增加1
                global_pull_index += 1  # 全局抽卡序号增加
                
                # 动态计算当前概率
                if pity_counter < 73:  # 前73次按0.6%概率出金
                    current_probability = 0.006
                elif pity_counter >= 90:
                    current_probability = 1.00  # 第90次触发小保底
                else:
                    # 第74-89次，概率线性增加6%
                    current_probability = 0.006 + (pity_counter - 73) * 0.06

                x = random.randint(1, 1000)/1000

                if x <= current_probability:
                    total_golds += 1
                    ten_pull_golds += 1
    
                    # 1. 先存真实水位，再清零
                    actual_pity = pity_counter
                    pity_counter = 0  

                    # 出金通用提示
                    print(f"\n\t第{i+1}次跃迁：⭐⭐⭐⭐⭐\033[1;33m恭喜你！抽到了五星角色！\033[0m")

                    # 2. 先计算 is_up_status
                    is_up_status = None 
                    if is_guaranteed:
                        is_up_status = True 
                        print(f"\n\t\033[1;3;33m",end="")
                        typewriter_print("恭喜你！这次抽到了")
                        time.sleep(0.3)  
                        print(f"\n\n\t\t   🎇⭐⭐⭐⭐⭐🎇当期限定角色！\033[0m")    
                        is_guaranteed = False
                    else:
                        if random.choice([True, False]):
                            is_up_status = True 
                            print(f"\n\t\033[1;3;33m",end="")
                            typewriter_print("恭喜你！这次抽到了")
                            time.sleep(0.3)  
                            print(f"\n\n\t\t   🎇⭐⭐⭐⭐⭐🎇当期限定角色！\033[0m")
                            time.sleep(0.45)  
                        else:
                            is_up_status = False 
                            print(f"\n\t\033[3;33m",end="")
                            typewriter_print("恭喜你！这次抽到了")
                            time.sleep(0.3)  
                            print(f"\n\n\t\t   常驻五星角色，有些遗憾，但下次必定出限定角色哦！\033[0m")
                            is_guaranteed = True  
                            time.sleep(0.45)  
                    
                    # 3. 带着真实数据存库（确保原来的 pity_counter + 1 删掉了）
                    save_to_db("十连", global_pull_index, actual_pity, True, is_up_status)

                else:
                    # 没出金直接存
                    save_to_db("十连", global_pull_index, pity_counter, False, None)
                    print(f"\n\t第{i+1}次跃迁：\033[1;34m有些遗憾，抽卡失败。\033[0m")
                    time.sleep(0.4)    
            
            print(f"\n本次十连抽卡中，你共{ten_pull_golds}次出金！")  #统计结果
        else:
            print("你没有足够的列车专票进行十连跃迁噢。")

    elif choice == "3":
        
        print("\n" + "=" * 25)
        print("======【列车跃迁统计】======")
        print(f"\033[36m累计抽卡次数：\033[0m{total_pulls}次")
        print(f"\033[36m累计出金次数：\033[0m{total_golds}次")
        
        if total_pulls > 0:
            gold_rate = (total_golds / total_pulls) * 100
            print(f"\033[1;3;36m出金率：\033[0m{gold_rate:.2f}%")
        else:
            print("出金率：0.00%")
        print("=" * 25 + "\n")

    elif choice == "4":
        print("\033[1;3;35m感谢你乘坐星穹列车！期待与你再次相遇！\033[0m")
        break

    else:
        print("无效的选项噢，请重新选择（1-4）吧！")
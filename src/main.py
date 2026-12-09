# 引入工具
import random
import time
import sys
import pymysql

from config import DB_CONFIG  # 引入刚刚新建的配置

# ---- 数据库连接 ----
try:
    db = pymysql.connect(**DB_CONFIG) # 使用双星号解包字典
    cursor = db.cursor()
except Exception as e:
    print(f"⚠️ 数据库连接失败: {e}")
    exit() 
    
# 👇 这个是存盘函数，必须有！
def save_to_db(pull_type, pull_index, pity, is_gold, is_up):
    sql = "INSERT INTO gacha_logs (pull_type, pull_index, pity_value, is_gold, is_up) VALUES (%s, %s, %s, %s, %s)"
    try:
        cursor.execute(sql, (pull_type, pull_index, pity, is_gold, is_up))
    except Exception as e:
        print(f"⚠️ 数据落盘失败: {e}")

def typewriter_print(text, delay=0.1):
    for char in text:
        sys.stdout.write(char)
        sys.stdout.flush()
        time.sleep(delay)

# ------加入统计系统和状态变量------
total_investments = 0    #总投入星琼数
tickets = 0              #总兑换列车专票数
total_pulls = 0          #总抽卡次数
total_golds = 0          #总抽卡出金次数

# 加入保底机制
pity_counter = 0        # 保底计数器，记录连续未出金的抽卡次数
is_guaranteed = False      # 是否触发保底机制的标志(True表示触发，False表示未触发)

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
                actual_pity = pity_counter # 👈 新增：先把真实水位存起来！
                pity_counter = 0  # 出金后，保底计数器重置
                total_golds += 1
    
                # ...（中间那些原样不动）...
                save_to_db("单抽", 1, actual_pity, True, is_up_status) # 👈 用 actual_pity
            
                
                print("\n\t⭐⭐⭐⭐⭐\033[1;33m恭喜你！抽到了五星角色！\033[0m")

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
                
                # 👇 出金存入数据库
                save_to_db("单抽", 1, pity_counter + 1, True, is_up_status)
            
            else:
                # 👇 没出金存入数据库
                save_to_db("单抽", 1, pity_counter, False, None)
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

                    actual_pity = pity_counter
                      
                    pity_counter = 0  # 出金后，保底计数器重置

                    # 出金通用提示
                    print(f"\n\t第{i+1}次跃迁：⭐⭐⭐⭐⭐\033[1;33m恭喜你！抽到了五星角色！\033[0m")

                    # ======歪卡判定开始======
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
                            typewriter_print("恭喜你！，这次抽到了")
                            time.sleep(0.3)  
                            print(f"\n\n\t\t   常驻五星角色，有些遗憾，但下次必定出限定角色哦！\033[0m")
                            is_guaranteed = True  
                            time.sleep(0.45)  
                    # ======歪卡判定结束======
    
                    # 👇 新增：十连出金存入数据库 (注意这里 pull_type 是"十连", pull_index 是 i+1)
                    save_to_db("十连", i + 1, actual_pity + 1, True, is_up_status)

                else:
                    # 👇 新增：十连没出金存入数据库
                    save_to_db("十连", i + 1, pity_counter, False, None)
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
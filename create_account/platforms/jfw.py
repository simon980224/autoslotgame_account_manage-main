from __future__ import annotations

import os
import platform
import random
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from create_account.actions import (
    AccountTextWriter,
    CreationResultCollector,
    account_password,
    creation_count,
)

LOGIN_URL = "https://ad.5688.io/#/agent-login"

def safe_click(driver, element, retry=3):
    """安全點擊元素，支援重試和 JavaScript 備用方案"""
    for attempt in range(retry):
        try:
            # 先捲動到元素位置
            driver.execute_script("arguments[0].scrollIntoView({behavior: 'auto', block: 'center'});", element)
            time.sleep(0.3)
            
            # 等待元素可點擊
            WebDriverWait(driver, 5).until(lambda d: element.is_displayed() and element.is_enabled())
            
            # 嘗試正常點擊
            element.click()
            return True
        except Exception as e:
            if attempt < retry - 1:
                print(f"點擊失敗 (嘗試 {attempt + 1}/{retry})，使用 JavaScript 點擊...")
                try:
                    driver.execute_script("arguments[0].click();", element)
                    return True
                except:
                    time.sleep(0.5)
            else:
                print(f"點擊失敗：{e}")
                raise
    return False

def safe_send_keys(driver, element, text, retry=3):
    """安全輸入文字，支援重試"""
    for attempt in range(retry):
        try:
            # 先捲動到元素位置
            driver.execute_script("arguments[0].scrollIntoView({behavior: 'auto', block: 'center'});", element)
            time.sleep(0.3)
            
            # 等待元素可互動
            WebDriverWait(driver, 5).until(lambda d: element.is_displayed() and element.is_enabled())
            
            # 清空並輸入
            element.clear()
            element.send_keys(text)
            return True
        except Exception as e:
            if attempt < retry - 1:
                print(f"輸入失敗 (嘗試 {attempt + 1}/{retry})，重試中...")
                time.sleep(0.5)
            else:
                print(f"輸入失敗：{e}")
                raise
    return False

def dismiss_new_password_dialog(driver, account=""):
    """
    偵測並關閉「設定新密碼」彈窗（用 JS 隱藏，不影響後續流程）
    """
    try:
        dialog = WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((By.XPATH,
                '//div[.//div[@class="my-dialog-head-title" and text()="設定新密碼"]]'
                '[contains(@class,"el-dialog")]'))
        )
        driver.execute_script(
            "arguments[0].closest('.el-dialog__wrapper').style.display='none';"
            "document.querySelector('.v-modal') && (document.querySelector('.v-modal').style.display='none');",
            dialog
        )
        time.sleep(3)
    except Exception:
        pass

def close_announcement_popup(driver, timeout: int = 5) -> bool:
    """關閉登入後可能出現的「代理公告」彈窗。"""
    try:
        dialog = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH,
                '//div[contains(@class,"el-dialog") and @role="dialog" '
                'and .//div[contains(@class,"my-dialog-head-title") and normalize-space()="代理公告"]]'))
        )
    except Exception:
        return False

    try:
        confirm_btn = dialog.find_element(
            By.XPATH,
            './/div[contains(@class,"foot-yellow-btn") and contains(normalize-space(),"確認")]'
        )
        driver.execute_script("arguments[0].click();", confirm_btn)
        WebDriverWait(driver, timeout).until(EC.staleness_of(dialog))
        print("已關閉代理公告彈窗")
        return True
    except Exception:
        try:
            driver.execute_script(
                "arguments[0].closest('.el-dialog__wrapper').style.display='none';"
                "document.querySelector('.v-modal') && (document.querySelector('.v-modal').style.display='none');",
                dialog
            )
            print("已關閉代理公告彈窗")
            return True
        except Exception:
            return False

def generate_random_name():
    """隨機生成暱稱：可能單姓 or 雙姓 + 兩字名字"""

    # 單姓
    single_last_names = [
        "陳","林","黃","張","李","王","吳","劉","蔡","楊","許","鄭","謝","洪","郭",
        "邱","曾","廖","賴","徐","周","葉","蘇","莊","呂","江","何","蕭","羅","高",
        "潘","簡","朱","鍾","彭","游","翁","戴","范","宋","余","程","連","唐","馬",
        "董","石"
    ]

    # 新增：雙姓
    double_last_names = [
        "歐陽", "司馬", "諸葛", "上官", "司徒", "夏侯", "張簡", "范姜", "南宮", "西門",
        "東方", "皇甫", "慕容", "長孫", "宇文", "司空", "公孫", "令狐"
    ]

    # 讓雙姓比率稍微低一點（自然一點）
    if random.random() < 0.1:  # 10% 使用雙姓
        last_name = random.choice(double_last_names)
    else:
        last_name = random.choice(single_last_names)

    # 名字第一字
    first_char_list = [
        "子","家","冠","宇","承","柏","俊","哲","冠","志","孟","宗","嘉","彥","佳","品",
        "宥","睿","建","廷","安","明","偉","宏","昇","志","紹","啟","書","博","凱","振",
        "元","文","立","弘","天","信","仲","仁","佑","皓","景","程","逸","誠","學","毅",
        "之","云","少","世","尚","思","詠","星","晨","瑞","德","遠","承","知","立","言",
        "怡","雅","淑","珮","欣","美","詩","柔","芷","心","郁","婉","雨","馨","語","安",
        "若","可","依","欣","妍","宛","庭","思","佩","佳","映","晨","希","千","以","書",
        "安","昕","采","子","鈺","欣","宸","芸","蓉","筱","靜","慧","寧","樂","沛","楚"
    ]
    
    # 名字第二字
    second_char_list = [
        "宇","軒","豪","翰","宏","霖","傑","翔","叡","哲","成","達","明","偉","凱","恩",
        "佑","宸","勳","銘","毅","揚","睿","誠","博","旭","辰","諺","瑞","康","勝","安",
        "廷","學","書","元","文","昌","榮","峰","朗","遠","杰","鈞","承","皓","然","禹",
        "婷","芬","琪","萱","雯","怡","蓉","慧","涵","玲","琳","筑","芊","瑜","妤","晴",
        "潔","嫻","菲","菁","安","柔","婕","璇","寧","欣","雅","惠","君","榕","珊","璐",
        "瑄","茹","薇","彤","昕","希","庭","婉","恩","喬","葳","蓁","芸","詩","羽","沁"
    ]

    # 兩字名字組合
    name = last_name + random.choice(first_char_list) + random.choice(second_char_list)
    return name

def get_desktop_path():
    """取得桌面路徑，支援 Windows/Mac，打包後也能正常運作"""
    try:
        # 方法 1：使用 os.path.expanduser (最常用)
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        if os.path.exists(desktop):
            print(f"桌面路徑：{desktop}")
            return desktop
        
        # 方法 2：Windows 專用 - 使用環境變數
        if platform.system() == "Windows":
            userprofile = os.environ.get("USERPROFILE")
            if userprofile:
                desktop = os.path.join(userprofile, "Desktop")
                if os.path.exists(desktop):
                    print(f"桌面路徑：{desktop}")
                    return desktop
            
            # 方法 3：Windows - 中文桌面
            desktop = os.path.join(userprofile, "桌面")
            if os.path.exists(desktop):
                print(f"桌面路徑：{desktop}")
                return desktop
        
        # 方法 4：備用方案 - 使用當前執行檔所在目錄
        if getattr(sys, 'frozen', False):
            # 打包後的 exe
            exe_dir = os.path.dirname(sys.executable)
        else:
            # 開發環境
            # v2 entry lived directly under create_account/; this module now
            # lives one directory deeper under platforms/.
            exe_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        
        print(f"⚠️ 無法找到桌面，使用程式所在目錄：{exe_dir}")
        return exe_dir
        
    except Exception as e:
        print(f"❌ 獲取桌面路徑失敗：{e}")
        # 最終備用方案：當前目錄
        current_dir = os.getcwd()
        print(f"⚠️ 使用當前目錄：{current_dir}")
        return current_dir

def ensure_login_page_loaded(driver, max_retries: int = 10, timeout: int = 30) -> None:
    """確認登入按鈕已可點擊，否則重新整理"""

    login_btn_xpath = '//button[contains(@class,"login-btn") and not(@disabled)]'

    for attempt in range(1, max_retries + 1):
        try:
            WebDriverWait(driver, timeout).until(
                EC.element_to_be_clickable(
                    (By.XPATH, login_btn_xpath)
                )
            )
            print("登入頁面載入成功")
            return

        except Exception:
            print(f"第 {attempt}/{max_retries} 次未偵測到登入按鈕，重新整理中...")
            driver.refresh()
            time.sleep(2)

    print("多次重試後仍無法載入登入頁面，請檢查網路連線")

def login(driver, account, password):
    """使用提供的帳號密碼自動登入，並導向個人頁面"""

    # print(f"[{account}] 準備登入...")

    # === 2️⃣ 定位 XPath ===
    account_xpath = "//input[@placeholder='請輸入帳號']"
    password_xpath = "//input[@placeholder='請輸入密碼']"
    login_button_xpath = "//button[contains(@class, 'login-btn')]"

    wait = WebDriverWait(driver, 15)

    try:
        # 等待頁面完全載入
        # print(f"[{account}] 等待登入頁面載入...")
        time.sleep(3)

        # === 3️⃣ 輸入帳號 ===
        print(f"[{account}] 尋找帳號輸入欄位...")
        acc_el = wait.until(EC.presence_of_element_located((By.XPATH, account_xpath)))
        safe_send_keys(driver, acc_el, account)
        # print(f"[{account}] ✔ 已輸入帳號")

        # === 4️⃣ 輸入密碼 ===
        pwd_el = wait.until(EC.presence_of_element_located((By.XPATH, password_xpath)))
        safe_send_keys(driver, pwd_el, password)
        # print(f"[{account}] ✔ 已輸入密碼")

        # print(f"[{account}] 帳密輸入完成！")

        # === 5️⃣ 點擊登入按鈕 ===
        login_btn = wait.until(EC.element_to_be_clickable((By.XPATH, login_button_xpath)))
        safe_click(driver, login_btn)

        # 等待跳轉完成
        time.sleep(4)
        dismiss_new_password_dialog(driver, account)

    except Exception as e:
        print(f"[{account}] 登入時發生錯誤：{e}")
        print(f"[{account}] 提示：請檢查網頁是否正常載入，或 XPath 是否已變更")

def wait_for_loading(driver, timeout=20):
    """等待所有 loading 遮罩消失（全螢幕 + 局部）"""
    try:
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".el-loading-mask")
            )
        )
    except Exception:
        pass

def agent_control(driver, account, is_first_time=True):
    """登入完成後，依照順序點擊 代理控制 相關按鈕
    
    Args:
        driver: WebDriver 實例
        account: 帳號名稱
        is_first_time: 是否為第一次執行（第一次需要點擊帳號管理）
    """

    wait = WebDriverWait(driver, 15)

    if is_first_time:
        time.sleep(10)  # 第一次等待頁面加載
    else:
        time.sleep(2)  # 第二次開始只需短暫等待
    
    wait_for_loading(driver)  # 等待 loading 遮罩消失

    try:
        
        # === 1️⃣ 點擊「帳號管理」（只有第一次需要）===
        if is_first_time:
            account_manage_xpath = "//span[text()='帳號管理']"
            account_manage_btn = wait.until(EC.element_to_be_clickable((By.XPATH, account_manage_xpath)))
            account_manage_btn.click()
            # print(f"[{account}] ✔ 已點擊 帳號管理")
            time.sleep(3)  # 等待頁面加載

        # === 2️⃣ 點擊「代理帳號」 ===
        agent_button_xpath = "//span[text()='代理帳號']"
        agent_btn = wait.until(EC.element_to_be_clickable((By.XPATH, agent_button_xpath)))
        agent_btn.click()
        # print(f"[{account}] ✔ 已點擊 代理帳號")
        time.sleep(5)  # 等待頁面加載
        wait_for_loading(driver)

        # === 3️⃣ 點擊「直屬玩家」 ===
        direct_member_xpath = "//div[text()='直屬玩家']"
        dm_btn = wait.until(EC.element_to_be_clickable((By.XPATH, direct_member_xpath)))
        dm_btn.click()
        # print(f"[{account}] ✔ 已點擊 直屬玩家")
        time.sleep(2)  # 等待頁面加載
        wait_for_loading(driver)

        # === 4️⃣ 點擊「創建信用/現金玩家」 ===
        create_button_xpath = "//span[contains(text(), '創建信用/現金玩家')]"
        create_btn = wait.until(EC.element_to_be_clickable((By.XPATH, create_button_xpath)))
        create_btn.click()
        # print(f"[{account}] ✔ 已點擊 創建信用/現金玩家")
        time.sleep(2)  # 等待頁面加載
        wait_for_loading(driver)

        # === 5️⃣ 點擊「創建現金玩家」 ===
        cash_member_xpath = "//div[text()='創建現金玩家']"
        cash_btn = wait.until(EC.element_to_be_clickable((By.XPATH, cash_member_xpath)))
        cash_btn.click()
        # print(f"[{account}] ✔ 已點擊 創建現金玩家")
        time.sleep(2)  # 等待頁面加載
        wait_for_loading(driver)

        # === 6️⃣ 點擊「確認」 ===        
        confirm_button_xpath = "//span[text()=' 確認 ']"
        confirm_btn = wait.until(EC.element_to_be_clickable((By.XPATH, confirm_button_xpath)))
        confirm_btn.click()
        # print(f"[{account}] ✔ 已點擊 確認")
        time.sleep(5)  # 等待頁面加載

    except Exception as e:
        print(f"[{account}] agent_control 發生錯誤：{e}")

def create_account(driver, account):
    """
    創建會員帳號流程（不使用 safe_click）
    1. 下滑到隨機按鈕
    2. 點擊隨機
    3. 讀取帳號
    4. 填寫密碼（aaaa1111）
    """

    wait = WebDriverWait(driver, 10)

    # 使用 input type 和順序來定位不同欄位
    # 帳號：第一個 type="text" 且 placeholder="請輸入" 的欄位
    account_input_xpath = "(//input[@type='text' and @placeholder='請輸入'])[1]"
    ok_button_xpath = "//button[contains(@class,'pk-button-ok')]"
    next1_button_xpath = "//button[contains(@class, 'el-button') and contains(., '下一步')]"

    # 密碼：第一個 type="password" 且 name="password" 的欄位
    password_input_xpath = "//input[@type='password' and @name='password']"
    # 確認密碼：第二個 type="password" 且 placeholder="請輸入" 的欄位（沒有 name 屬性）
    comfirm_password_input_xpath = "(//input[@type='password' and @placeholder='請輸入' and not(@name)])[1]"

    # ⭐ 固定密碼
    default_password = "Aaaa1111?"

    print(f"[{account}] 準備生成隨機帳號...")

    # === 0️⃣ 若有彈窗，先按 OK 關閉 ===
    try:
        ok_btn = driver.find_element(By.XPATH, ok_button_xpath)
        if ok_btn.is_displayed():
            print(f"[{account}] 偵測到彈窗 → 點擊 OK")
            safe_click(driver, ok_btn)
            time.sleep(0.5)
    except:
        pass

    # === 2️⃣ 點擊隨機開關 ===

    # 改用 switch 開關定位隨機功能
    random_switch_xpath = "//span[text()='隨機']"
    random_switch = wait.until(EC.element_to_be_clickable((By.XPATH, random_switch_xpath)))
    safe_click(driver, random_switch)
    # print(f"[{account}] 已點擊隨機開關")
    time.sleep(3)  # 等待帳號生成

    # === 3️⃣ 讀取生成帳號 ===
    account_input = wait.until(
        EC.presence_of_element_located((By.XPATH, account_input_xpath))
    )
    account_value = account_input.get_attribute("value")

    if not account_value:
        time.sleep(1)
        account_value = account_input.get_attribute("value")

    print(f"[{account}] 生成帳號：{account_value}")

    # === 4️⃣ 填入密碼 ===
    password_input = wait.until(
        EC.presence_of_element_located((By.XPATH, password_input_xpath))
    )
    safe_send_keys(driver, password_input, default_password)
    # print(f"[{account}] 已輸入密碼：{default_password}")

    comfirm_password_input = wait.until(
        EC.presence_of_element_located((By.XPATH, comfirm_password_input_xpath))
    )
    safe_send_keys(driver, comfirm_password_input, default_password)
    # print(f"[{account}] 已輸入確認密碼：{default_password}")

    # === 5️⃣ 填入暱稱 ===
    # 暱稱：第二個 type="text" 且 placeholder="請輸入" 的欄位
    nickname_xpath = "(//input[@type='text' and @placeholder='請輸入'])[2]"

    nickname_input = wait.until(
        EC.presence_of_element_located((By.XPATH, nickname_xpath))
    )

    nickname = generate_random_name()
    safe_send_keys(driver, nickname_input, nickname)

    print(f"[{account}] 已輸入暱稱：{nickname}")
    time.sleep(1)
    
    # === 6️⃣ 點擊下一步 === 
    next1_button = wait.until(EC.element_to_be_clickable((By.XPATH, next1_button_xpath)))
    safe_click(driver, next1_button)
    time.sleep(3)  # 等待下一頁加載

    # 若要回傳整組資訊，可以這樣：
    return {
        "account": account_value,
        "password": default_password
    }

def set_credit_limit(driver, account):
    """設定額度為固定 5000，並按下下一步"""

    wait = WebDriverWait(driver, 10)

    # 額度輸入框：type="text" 的 input
    credit_input_xpath = "//input[@type='text' and contains(@class, 'el-input__inner')]"
    # 下一步按鈕：使用按鈕文字
    next2_button_xpath = "//button[contains(@class, 'el-button') and contains(., '下一步')]"

    limit_value = "5000"  # 固定額度

    print(f"[{account}] 開始設定額度為 5000 ...")

    # === 1️⃣ 找到額度輸入框 ===
    credit_input = wait.until(
        EC.presence_of_element_located((By.XPATH, credit_input_xpath))
    )

    # === 2️⃣ 輸入額度 ===
    safe_send_keys(driver, credit_input, limit_value)
    # print(f"[{account}] 已輸入額度：{limit_value}")

    time.sleep(0.3)

    # === 3️⃣ 按下下一步 ===
    next_button = wait.until(
        EC.element_to_be_clickable((By.XPATH, next2_button_xpath))
    )
    safe_click(driver, next_button)

    # print(f"[{account}] 已按下下一步（Next）")
    time.sleep(3)

def hold_position(driver, account):
    """點擊下一步按鈕，然後下滑並點擊保存按鈕"""

    wait = WebDriverWait(driver, 10)

    # === 1️⃣ 往下滑動找到下一步按鈕 ===
    next_btn_xpath = "//button[contains(@class, 'el-button') and contains(., '下一步')]"
    next_btn = wait.until(EC.presence_of_element_located((By.XPATH, next_btn_xpath)))
    
    # 下滑到下一步按鈕
    driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", next_btn)
    # print(f"[{account}] 已下滑到下一步按鈕")
    time.sleep(1)
    
    # 點擊下一步
    next_btn = wait.until(EC.element_to_be_clickable((By.XPATH, next_btn_xpath)))
    safe_click(driver, next_btn)
    # print(f"[{account}] ✔ 已點擊下一步")
    time.sleep(2)

    # === 2️⃣ 找到保存按鈕並下滑 ===
    save_btn_xpath = "//div[contains(@class, 'save') and text()='保存']"
    save_btn = wait.until(EC.presence_of_element_located((By.XPATH, save_btn_xpath)))
    
    # 下滑到保存按鈕
    driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", save_btn)
    # print(f"[{account}] 已下滑到保存按鈕")
    time.sleep(2)

    # === 3️⃣ 點擊保存 ===
    save_btn = wait.until(EC.element_to_be_clickable((By.XPATH, save_btn_xpath)))
    safe_click(driver, save_btn)
    # print(f"[{account}] ✔ 已點擊保存")
    time.sleep(2)

def risk_control(driver, account):
    """
    封控（risk control）點擊下一步 → 點擊創建
    返回值：True 表示成功，False 表示失敗（不應寫入 txt）
    """

    wait = WebDriverWait(driver, 15)

    # print(f"[{account}] 進入封控流程...")
    
    try:
        # === 1️⃣ 點擊下一步 ===
        next_btn_xpath = "//button[contains(@class, 'el-button') and contains(., '下一步')]"
        next_btn = wait.until(EC.element_to_be_clickable((By.XPATH, next_btn_xpath)))
        safe_click(driver, next_btn)
        # print(f"[{account}] ✔ 已點擊下一步")
        time.sleep(3)
        
        # === 2️⃣ 點擊創建(使用更精確的 XPath，避免點到創建會員)===
        create_btn_xpath = "//button[contains(@class, 'confirm-btn') and contains(., '創建')]"
        create_btn = wait.until(EC.element_to_be_clickable((By.XPATH, create_btn_xpath)))
        safe_click(driver, create_btn)
        # print(f"[{account}] ✔ 已點擊創建")
        time.sleep(5)
        
        # === 3️⃣ 導回主頁面防止 bug ===
        driver.get("https://ad.5688.io/#/agent/index/index")
        # print(f"[{account}] ✔ 已導回主頁面")
        time.sleep(2)
        dismiss_new_password_dialog(driver, account)
        
        # === 4️⃣ 沒報錯就是成功 ===
        print(f"[{account}] ✔ 創建成功")
        return True
        
    except Exception as e:
        print(f"[{account}] ✗ 創建失敗: {e}")
        return False

@dataclass
class JfwCreatePlatform:
    key: str = "jfw"
    browser_profile: str = "jfw"
    proxy_profile: str = "jfw"
    collector: CreationResultCollector = field(default_factory=CreationResultCollector)

    def workflow(self, driver, item) -> None:
        account = item.account_key
        password = account_password(item)
        count = creation_count(item)
        self.collector.start(account, count)
        print(f"\n[{account}] ========== 開始處理 ==========")
        print(f"[{account}] 將創建 {count} 隻帳號")
        try:
            driver.get(LOGIN_URL)
            ensure_login_page_loaded(driver)
            login(driver, account, password)
            close_announcement_popup(driver)

            txt_path = Path(get_desktop_path()) / f"{account}.txt"
            print(f"[{account}]  TXT 檔案將儲存至：{txt_path}")
            writer = AccountTextWriter(txt_path)
            writer.initialize(account, password)

            for index in range(1, count + 1):
                print(f"\n[{account}] ===== 開始創建第 {index}/{count} 隻帳號 =====")
                agent_control(driver, account, index == 1)
                created_account = create_account(driver, account)
                print(f"[{account}] 本次創建的帳號：{created_account}")
                set_credit_limit(driver, account)
                hold_position(driver, account)
                success = risk_control(driver, account)
                if success:
                    writer.append(created_account)
                    self.collector.success(account, created_account)
                    print(f"[{account}] ✓ 已寫入：{created_account} → {txt_path}")
                else:
                    self.collector.failure(account)
                    print(f"[{account}] ✗ 創建失敗（可能帳號已滿），本次帳號不寫入 txt")
                    print(f"[{account}] 建議檢查代理帳號是否已達上限")

            print(f"\n[{account}] 全部 {count} 隻帳號創建完畢！")
            print(f"[{account}] 5 秒後關閉瀏覽器...")
            time.sleep(5)
            print(f"[{account}] ========== 處理完成 ==========\n")
        except Exception as error:
            self.collector.failure(account)
            self.collector.workflow_failed(account, error)
            raise

    def print_summary(self) -> None:
        for item in self.collector.snapshot():
            print(
                f"[{item.login_account}] 建立結果：成功 {len(item.created)}，"
                f"失敗 {item.failed}，要求 {item.requested}"
            )


def create_platform(platform: str) -> JfwCreatePlatform:
    if platform != "jfw":
        raise ValueError(f"JFW 模組不支援平台：{platform}")
    return JfwCreatePlatform()


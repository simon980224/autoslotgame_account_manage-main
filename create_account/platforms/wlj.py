from __future__ import annotations

import random
import time
import traceback
from dataclasses import dataclass, field

from colorama import Fore, Style
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from core.logger import PRINT_LOCK as print_lock
from create_account.actions import (
    AccountTextWriter,
    CreationResultCollector,
    account_password,
    creation_count,
    desktop_output_path,
)

URL = "https://ogwag88.com/#/login"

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

def login(driver, account, password):
    """使用提供的帳號密碼自動登入"""

    print(f"已儲存帳號密碼，準備登入...")

    # === 2️⃣ 定位 XPath ===
    account_xpath = "//label[contains(text(),'帳號')]/input[@type='text']"
    password_xpath = "//label[contains(text(),'密碼')]/input[@type='password']"
    login_button_xpath = "//div[@class='button-block']/button[.//span[text()='登入']]"

    try:
        # === 3️⃣ 輸入帳號 ===
        acc_el = driver.find_element("xpath", account_xpath)
        acc_el.clear()
        acc_el.send_keys(account)
        # print("已輸入帳號")

        # === 4️⃣ 輸入密碼 ===
        pwd_el = driver.find_element("xpath", password_xpath)
        pwd_el.clear()
        pwd_el.send_keys(password)
        # print("已輸入密碼")
        time.sleep(0.5)

        print("帳密輸入完成")

        # === 5️⃣ 點擊登入按鈕 ===
        login_btn = driver.find_element("xpath", login_button_xpath)
        login_btn.click()

        # 等待跳轉完成
        time.sleep(5)

        # 關閉公告彈窗
        try:
            # print("檢查是否有公告彈窗...")
            close_button = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[.//span[text()='確 認']]"))
            )
            close_button.click()
            # print("已關閉公告彈窗")
            time.sleep(1)
        except:
            print("未發現公告彈窗或已關閉")

    except Exception as e:
        print(" 登入時發生錯誤:", e)

    # 回傳登入帳密（寫 txt 用）
    return account, password

def navigate_to_member_management(driver):
    """導航到會員管理頁面。"""
    try:
        # 先嘗試找側邊選單，如果選單未打開則點擊按鈕打開
        try:
            print(Fore.CYAN + "檢查側邊選單狀態..." + Style.RESET_ALL)
            management_menu = driver.find_element(
                By.XPATH,
                "//a[@class='memberSpan' and @id='/management']",
            )
            if not management_menu.is_displayed():
                raise Exception("選單未打開")
        except Exception:
            print(Fore.CYAN + "側邊選單未打開，正在點擊打開按鈕..." + Style.RESET_ALL)
            sidebar_button = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//button[contains(@class, 'sidebar-back-icon')]")
                )
            )
            sidebar_button.click()
            time.sleep(2)

        print(Fore.CYAN + "正在點擊「管理」..." + Style.RESET_ALL)
        management_menu = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable(
                (By.XPATH, "//a[@class='memberSpan' and @id='/management']")
            )
        )
        management_menu.click()
        time.sleep(2)

        # print(Fore.CYAN + "正在點擊「當前帳號」..." + Style.RESET_ALL)
        current_account_node = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//div[@class='tree-view']//div[contains(@class, 'node-label') and contains(@class, 'active')]",
                )
            )
        )
        current_account_node.click()
        time.sleep(2)

        # print(Fore.CYAN + "正在收起帳號側邊樹..." + Style.RESET_ALL)
        agent_back_button = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable(
                (By.XPATH, "//a[contains(@class, 'agentBack')]")
            )
        )
        agent_back_button.click()
        time.sleep(2)

        # print(Fore.CYAN + "正在收起外層側邊樹..." + Style.RESET_ALL)
        row_button = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable(
                (By.XPATH, "/html/body/div/div/div/div[4]/div[1]/button[4]")
            )
        )
        row_button.click()
        time.sleep(2)

        print(Fore.CYAN + "正在點擊「會員」按鈕..." + Style.RESET_ALL)
        member_buttons = WebDriverWait(driver, 20).until(
            lambda current_driver: [
                button
                for button in current_driver.find_elements(
                    By.XPATH,
                    "//button[contains(@class, 'tab-btn') and normalize-space()='會員']",
                )
                if button.is_displayed() and button.is_enabled()
            ]
        )
        member_buttons[0].click()
        time.sleep(2)

        print(Fore.GREEN + "成功進入會員管理頁面！" + Style.RESET_ALL)
    except Exception as e:
        print(
            Fore.RED
            + f"導航到會員管理失敗 ({type(e).__name__}): {e}"
            + Style.RESET_ALL
        )
        raise

def create_account(driver):
    """
    創建會員帳號流程（新版對話框）
    2. 點擊新增會員
    3. 填寫所有資料（帳號、密碼、暱稱、額度、限紅、封頂）
    4. 點擊送出
    """

    wait = WebDriverWait(driver, 15)  # 增加等待時間到15秒

    def safe_click(element, description="元素"):
        """安全點擊元素，嘗試多種方法"""
        try:
            # 方法1: 標準點擊
            element.click()
            # print(f"✓ {description} - 標準點擊成功")
            return True
        except:
            try:
                # 方法2: JavaScript點擊
                driver.execute_script("arguments[0].click();", element)
                # print(f"✓ {description} - JavaScript點擊成功")
                return True
            except:
                try:
                    # 方法3: 移動到元素後點擊
                    from selenium.webdriver.common.action_chains import ActionChains
                    ActionChains(driver).move_to_element(element).click().perform()
                    # print(f"✓ {description} - ActionChains點擊成功")
                    return True
                except Exception as e:
                    print(f"❌ {description} - 所有點擊方法都失敗：{e}")
                    return False

    try:
        add_member_xpath = "//button[contains(@class, 'add-btn') and contains(text(), '新增會員')]"

        # === 2️⃣ 點擊新增會員按鈕，開啟對話框 ===
        
        add_member_btn = wait.until(EC.presence_of_element_located((By.XPATH, add_member_xpath)))
        # print("✓ 找到新增會員按鈕！")
        
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", add_member_btn)
        time.sleep(1)
        safe_click(add_member_btn, "新增會員按鈕")
        time.sleep(3)

        # === 3️⃣ 自動生成帳號按鈕 ===
        # print("尋找自動生成按鈕...")
        auto_gen_xpath = "//button[contains(@class, 'auto-generate-btn') and contains(text(), '自動生成')]"
        auto_gen_btn = wait.until(EC.presence_of_element_located((By.XPATH, auto_gen_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", auto_gen_btn)
        time.sleep(1)
        auto_gen_btn = wait.until(EC.element_to_be_clickable((By.XPATH, auto_gen_xpath)))
        safe_click(auto_gen_btn, "自動生成按鈕")
        time.sleep(3)

        # === 4️⃣ 讀取生成的帳號 ===
        account_value = None
        # print("正在讀取帳號...")
        
        account_input_xpath = "//div[contains(@class, 'input-block')]//label[.//p[contains(text(), '會員')]]//input[@type='text']"
        
        for attempt in range(10):
            try:
                account_input = driver.find_element(By.XPATH, account_input_xpath)
                account_value = account_input.get_attribute('value')
                
                if account_value and len(account_value) >= 4:
                    # print(f"讀取到帳號：{account_value}")
                    break
                time.sleep(1)
            except Exception as e:
                if attempt == 9:
                    print(f"讀取帳號失敗：{e}")
                time.sleep(1)
        
        if not account_value:
            print("無法讀取帳號")
            account_value = "ERROR_NO_ACCOUNT"

        # === 5️⃣ 填入密碼（兩個密碼輸入框）===
        # print("填入密碼...")
        default_password = "bbbb8888@"
        
        password_inputs = driver.find_elements(By.XPATH, "//div[contains(@class, 'input-password')]//input[@type='password']")
        
        if len(password_inputs) >= 2:
            password_inputs[0].clear()
            password_inputs[0].send_keys(default_password)
            
            password_inputs[1].clear()
            password_inputs[1].send_keys(default_password)
            # print("✓ 已填入密碼")
        else:
            print(f"只找到 {len(password_inputs)} 個密碼輸入框")
        
        # === 6️⃣ 填入暱稱 ===
        # print("填入暱稱...")
        nickname = generate_random_name()
        nickname_xpath = "//label[.//p[contains(text(), '暱稱')]]//input[@type='text']"
        nickname_input = wait.until(EC.presence_of_element_located((By.XPATH, nickname_xpath)))
        nickname_input.clear()
        nickname_input.send_keys(nickname)
        # print(f"✓ 已填入暱稱：{nickname}")
        time.sleep(0.5)

        # === 7️⃣ 下滑到玩家額度區域 ===
        # print("設定玩家額度...")
        credit_section_xpath = "//p[contains(@class, 'block-title') and contains(text(), '2.玩家額度設定')]"
        credit_section = wait.until(EC.presence_of_element_located((By.XPATH, credit_section_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", credit_section)
        time.sleep(1)

        # === 8️⃣ 填入玩家額度 5000 ===
        credit_input_xpath = "//p[contains(text(), '2.玩家額度設定')]/following-sibling::div//input[@type='text']"
        credit_input = wait.until(EC.presence_of_element_located((By.XPATH, credit_input_xpath)))
        credit_input.clear()
        credit_input.send_keys("5000")
        # print("✓ 已填入額度：5000")
        time.sleep(0.5)

        # === 9️⃣ 下滑到真人限紅區域 ===
        # print("設定真人限紅...")
        limit_section_xpath = "//p[contains(@class, 'block-title') and contains(text(), '5.真人限紅')]"
        limit_section = wait.until(EC.presence_of_element_located((By.XPATH, limit_section_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", limit_section)
        time.sleep(1)

        # === 🔟 選擇第一個真人限紅 ===
        try:
            # print("選擇真人限紅...")
            first_limit_checkbox = driver.find_element(By.XPATH, "//p[contains(text(), '5.真人限紅')]/following-sibling::div//input[@type='checkbox'][1]")
            if not first_limit_checkbox.is_selected():
                safe_click(first_limit_checkbox, "限紅選項")
            time.sleep(0.5)
        except Exception as e:
            print(f"⚠ 選擇限紅時出錯：{e}")

        # === 1️⃣2️⃣ 點擊送出按鈕 ===
        # print("點擊送出按鈕...")
        submit_btn_xpath = "//button[contains(@class, 'primary-button') and contains(text(), '送出')]"
        submit_btn = wait.until(EC.presence_of_element_located((By.XPATH, submit_btn_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", submit_btn)
        time.sleep(1)
        submit_btn = wait.until(EC.element_to_be_clickable((By.XPATH, submit_btn_xpath)))
        safe_click(submit_btn, "送出按鈕")
        time.sleep(5)

        # === 1️⃣3️⃣ 等待創建完成對話框並點擊關閉按鈕 ===
        try:
            # print("等待創建完成對話框...")
            close_dialog_xpath = "//button[contains(@class, 'secondary-button') and contains(text(), '關閉')]"
            
            # 使用更長的等待時間（60秒），應對伺服器慢的情況
            long_wait = WebDriverWait(driver, 60)
            
            # 嘗試最多3次點擊關閉按鈕
            max_attempts = 3
            for attempt in range(1, max_attempts + 1):
                try:
                    close_btn = long_wait.until(EC.element_to_be_clickable((By.XPATH, close_dialog_xpath)))
                    # print(f"✓ 找到關閉按鈕（第 {attempt} 次嘗試）")
                    safe_click(close_btn, "關閉對話框按鈕")
                    time.sleep(3)
                    # print("✓ 已關閉創建完成對話框")
                    break  # 成功則跳出循環
                except Exception as retry_error:
                    if attempt < max_attempts:
                        print(f"⚠ 第 {attempt} 次關閉對話框失敗，{2} 秒後重試...")
                        time.sleep(2)
                    else:
                        print(f"⚠ 已嘗試 {max_attempts} 次仍無法關閉對話框，繼續執行（帳號已創建成功）")
            
        except Exception as e:
            print(f"⚠ 關閉對話框時出錯（帳號已創建成功，可忽略此錯誤）")

        return {
            "account": account_value,
            "password": default_password
        }
        
    except Exception as e:
        print(f"❌ 創建帳號時發生錯誤：{e}")
        print(f"錯誤類型：{type(e).__name__}")
        import traceback
        print(f"詳細錯誤：{traceback.format_exc()}")
        raise

@dataclass
class WljCreatePlatform:
    key: str = "wlj"
    browser_profile: str = "wlj"
    proxy_profile: str = "wlj"
    collector: CreationResultCollector = field(default_factory=CreationResultCollector)

    def workflow(self, driver, item) -> None:
        agent_account = item.account_key
        agent_password = account_password(item)
        count = creation_count(item)
        prefix = f"[{agent_account}]"
        self.collector.start(agent_account, count)
        try:
            driver.get(URL)
            time.sleep(2)
            with print_lock:
                print(Fore.CYAN + f"{prefix} 正在登入..." + Style.RESET_ALL)
            login(driver, agent_account, agent_password)
            with print_lock:
                print(Fore.CYAN + f"{prefix} 導航到會員管理..." + Style.RESET_ALL)
            navigate_to_member_management(driver)

            writer = AccountTextWriter(desktop_output_path(agent_account))
            writer.initialize(agent_account, agent_password)
            print(Fore.CYAN + f"{prefix} 將創建 {count} 隻帳號" + Style.RESET_ALL)

            for index in range(1, count + 1):
                print(Fore.YELLOW + f"\n{prefix} 開始創建第 {index}/{count} 隻帳號" + Style.RESET_ALL)
                created_account = create_account(driver)
                print(Fore.GREEN + f"{prefix} 本次創建的帳號：{created_account}" + Style.RESET_ALL)
                writer.append(created_account)
                self.collector.success(agent_account, created_account)
                print(Fore.GREEN + f"{prefix} 已寫入：{created_account} -> {writer.path}" + Style.RESET_ALL)

            with print_lock:
                print(Fore.GREEN + f"\n{prefix} ✓ 全部 {count} 隻帳號創建完成!" + Style.RESET_ALL)
        except Exception as error:
            self.collector.failure(agent_account)
            self.collector.workflow_failed(agent_account, error)
            raise

    def print_summary(self) -> None:
        for item in self.collector.snapshot():
            print(
                f"[{item.login_account}] 建立結果：成功 {len(item.created)}，"
                f"失敗 {item.failed}，要求 {item.requested}"
            )


def create_platform(platform: str) -> WljCreatePlatform:
    if platform != "wlj":
        raise ValueError(f"WLJ 模組不支援平台：{platform}")
    return WljCreatePlatform()


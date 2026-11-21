from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from colorama import Fore, Style
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
)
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

FIN_URL = "https://admin.fin88.app"
PLUS_URL = "https://admin.plus-win.vip"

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
        "家","冠","孟","志","承","柏","俊","冠","子","宇","怡","雅","淑","珮","品","欣",
        "嘉","彥","佳","宗","昇","美","詩","柔","芷","心","宥","睿","建","哲","廷","瑜",
        "郁","婉","雨","馨","明","偉","宏","諾","安","雲","語"
    ]
    
    # 名字第二字
    second_char_list = [
        "瑋","宇","軒","豪","翰","翰","宏","霖","傑","翔","叡","君","婷","芬","琪","萱",
        "婷","雯","萱","怡","蓉","慧","涵","婷","玲","琳","筑","芊","瑜","妤","平","晴",
        "哲","豪","明","偉","哲","成","達","潔","嫻","安","菲","菁"
    ]

    # 兩字名字組合
    name = last_name + random.choice(first_char_list) + random.choice(second_char_list)
    return name

def wait_for_loading(driver, timeout=20):
    """等待所有 loading 遮罩消失"""
    try:
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".el-loading-mask")
            )
        )
    except Exception:
        pass

def close_announcement_popup(driver, wait_seconds=3.0):
    """
    點擊公告彈窗中的「確認」按鈕，讓網站正常處理關閉事件。

    在指定時間內持續檢查，避免漏掉延遲出現的第二個公告。
    """
    closed_count = 0
    deadline = time.monotonic() + wait_seconds
    confirm_button_xpath = (
        "//div[contains(concat(' ', normalize-space(@class), ' '), "
        "' ant-modal-content ')]"
        "//button[contains(concat(' ', normalize-space(@class), ' '), "
        "' ant-btn-primary ')]"
        "[.//span[translate(normalize-space(.), ' ', '')='確認']]"
    )

    def find_visible_confirm_button(current_driver):
        buttons = current_driver.find_elements(By.XPATH, confirm_button_xpath)
        for button in reversed(buttons):
            if button.is_displayed() and button.is_enabled():
                return button
        return False

    def button_is_closed(button):
        try:
            return not button.is_displayed()
        except StaleElementReferenceException:
            return True

    while time.monotonic() < deadline and closed_count < 10:
        remaining = deadline - time.monotonic()
        try:
            confirm_button = WebDriverWait(
                driver,
                min(0.75, max(remaining, 0.1)),
                poll_frequency=0.1,
            ).until(find_visible_confirm_button)
        except TimeoutException:
            continue

        try:
            confirm_button.click()
            closed_count += 1

            remaining = deadline - time.monotonic()
            if remaining > 0:
                try:
                    WebDriverWait(
                        driver,
                        min(1.0, remaining),
                        poll_frequency=0.1,
                    ).until(lambda _: button_is_closed(confirm_button))
                except TimeoutException:
                    pass
        except (ElementClickInterceptedException, StaleElementReferenceException):
            time.sleep(0.2)
        except Exception as error:
            print(f"點擊公告確認按鈕時出錯（可忽略）: {error}")
            break

    return closed_count

def click_after_closing_announcements(driver, xpath, timeout=20):
    """點擊公告確認按鈕後再點擊元素；若仍被遮擋則自動重試。"""
    last_error = None

    for attempt in range(3):
        close_announcement_popup(driver, wait_seconds=1.0 if attempt == 0 else 3.0)
        element = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable((By.XPATH, xpath))
        )
        try:
            element.click()
            return element
        except ElementClickInterceptedException as error:
            last_error = error

    if last_error:
        raise last_error
    raise RuntimeError(f"無法點擊元素: {xpath}")

def login(driver, account, password):
    """使用提供的帳號密碼自動登入"""

    print(f"已儲存帳號密碼，準備登入...")

    account_xpath = "//input[@id='form_item_account']"
    password_xpath = "//input[@id='form_item_password']"
    login_button_xpath = "//button/span[text()='登 錄']/parent::button"

    try:
        wait = WebDriverWait(driver, 60)

        # === 3️⃣ 輸入帳號 ===
        acc_el = wait.until(EC.presence_of_element_located((By.XPATH, account_xpath)))
        acc_el.clear()
        acc_el.send_keys(account)

        # === 4️⃣ 輸入密碼 ===
        pwd_el = wait.until(EC.presence_of_element_located((By.XPATH, password_xpath)))
        pwd_el.clear()
        pwd_el.send_keys(password)

        # === 5️⃣ 點擊登入按鈕 ===
        login_btn = wait.until(EC.element_to_be_clickable((By.XPATH, login_button_xpath)))
        login_btn.click()
        wait_for_loading(driver)

        # 等待跳轉完成
        time.sleep(5)

        # 透過原生點擊關閉公告，讓網站正常收到「確認」事件
        closed_count = close_announcement_popup(driver)
        if not closed_count:
            print("未發現公告彈窗或已關閉")

    except Exception as e:
        print(" 登入時發生錯誤:", e)

    return account, password

def agent_control(driver):
    """登入完成後，依照順序點擊 代理控制 相關按鈕"""

    wait = WebDriverWait(driver, 20)

    time.sleep(2)  # 等待頁面加載

    try:
        # === 1️⃣ 點擊「agent_button」(下線代理管理) ===
        # print("尋找下線代理管理按鈕...")
        agent_button_xpath = "//li[contains(@class, 'vben-menu-item')]//span[text()='下線代理管理']"
        
        # 先確認元素存在
        agent_btn = wait.until(EC.presence_of_element_located((By.XPATH, agent_button_xpath)))
        
        # 滾動到元素位置
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", agent_btn)
        time.sleep(1)
        
        # 等待可點擊並點擊
        agent_btn = click_after_closing_announcements(
            driver, agent_button_xpath, timeout=20
        )
        wait_for_loading(driver)
        # print("已點擊 agent_button")
        time.sleep(2)  # 等待頁面加載

        # === 2️⃣ 點擊「direct_member」(會員管理) ===
        # print("尋找會員管理按鈕...")
        direct_member_xpath = "//label[contains(@class, 'ant-radio-button-wrapper')]//span[text()='會員管理']"

        print("等待驗證完成與會員管理頁面載入...")
        dm_btn = WebDriverWait(driver, 180).until(
            EC.presence_of_element_located((By.XPATH, direct_member_xpath))
        )

        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", dm_btn)
        time.sleep(1)

        dm_btn = wait.until(EC.element_to_be_clickable((By.XPATH, direct_member_xpath)))
        dm_btn.click()
        wait_for_loading(driver)
        # print("已點擊 direct_member")
        time.sleep(3)  # 等待頁面加載
        
        # === 3️⃣ 點擊「create_button」(新建會員) ===
        # print("尋找新建會員按鈕...")
        create_button_xpath = "//button[contains(@class, 'ant-btn-primary')]//span[text()='新建會員']"
        
        create_btn = wait.until(EC.presence_of_element_located((By.XPATH, create_button_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", create_btn)
        time.sleep(1)
        
        create_btn = wait.until(EC.element_to_be_clickable((By.XPATH, create_button_xpath)))
        create_btn.click()
        wait_for_loading(driver)
        # print("已點擊 create_button")
        time.sleep(3)  # 等待頁面加載

    except Exception as e:
        print("agent_control 發生錯誤：", e)
        print(" 提示：請確認是否已成功登入並停留在正確頁面")

def create_account(driver):
    """
    創建會員帳號流程（不使用 safe_click）
    1. 下滑到隨機按鈕
    2. 點擊隨機
    3. 讀取帳號
    4. 填寫密碼（aaaa1111）
    """

    wait = WebDriverWait(driver, 10)

    random_btn_xpath = "//button[contains(@class, 'ant-btn-primary')]//span[text()='自動生成']/parent::button"
    account_input_xpath = "//input[@id='form_item_accountNo']"
    next1_button_xpath = "//button[contains(@class, 'ant-btn-primary')]//span[text()='下一步']/parent::button"

    # ⭐ 新增：密碼欄位 XPath
    password_input_xpath = "//input[@id='form_item_pwd']"
    comfirm_password_input_xpath = "//input[@id='form_item_pwd2']"

    # ⭐ 固定密碼
    default_password = "aaaa1111"

    # === 2️⃣ 點擊隨機按鈕 ===
    random_btn = wait.until(EC.element_to_be_clickable((By.XPATH, random_btn_xpath)))
    random_btn.click()
    wait_for_loading(driver)
    # print("已點擊自動生成按鈕，等待帳號生成...")
    time.sleep(5)  # 等待系統生成帳號

    # === 3️⃣ 從頁面 HTML 提取帳號 ===
    account_value = None
    print("正在讀取帳號...")
    
    for attempt in range(10):
        try:
            import re
            page_source = driver.page_source
            
            # 用正則表達式從 HTML 中提取帳號
            match = re.search(r'id="form_item_accountNo"[^>]*value="([^"]+)"', page_source)
            
            if match and match.group(1):
                account_value = match.group(1)
                # print(f"成功讀取帳號：{account_value}")
                break
            else:
                # print(f"第 {attempt + 1} 次嘗試，帳號尚未生成...")
                time.sleep(1)
                
        except Exception as e:
            # print(f"第 {attempt + 1} 次讀取失敗：{e}")
            time.sleep(1)
    
    if not account_value:
        print(" 無法讀取帳號")
        account_value = "ERROR_NO_ACCOUNT"

    # === 4️⃣ 填入密碼 ===
    password_input = wait.until(
        EC.presence_of_element_located((By.XPATH, password_input_xpath))
    )
    password_input.clear()
    password_input.send_keys(default_password)
    # print(f"已輸入密碼：{default_password}")

    comfirm_password_input = wait.until(
        EC.presence_of_element_located((By.XPATH, comfirm_password_input_xpath))
    )
    comfirm_password_input.clear()
    comfirm_password_input.send_keys(default_password)
    # print(f"已輸入確認密碼：{default_password}")

    # === 5️⃣ 填入暱稱 ===
    nickname_xpath = "//input[@id='form_item_nickName']"

    nickname_input = wait.until(
        EC.presence_of_element_located((By.XPATH, nickname_xpath))
    )

    nickname = generate_random_name()
    nickname_input.clear()
    nickname_input.send_keys(nickname)

    # print(f"已輸入暱稱：{nickname}")
    time.sleep(1)
    
    # === 6️⃣ 點擊下一步 === 
    next1_button = wait.until(EC.element_to_be_clickable((By.XPATH, next1_button_xpath)))
    next1_button.click()
    wait_for_loading(driver)
    time.sleep(3)  # 等待下一頁加載

    # 若要回傳整組資訊，可以這樣：
    return {
        "account": account_value,
        "password": default_password
    }

def set_credit_limit(driver):
    """
    設定額度為固定 5000，並按下下一步
    """

    wait = WebDriverWait(driver, 10)

    credit_input_xpath = "//input[@id='form_item_remain']"
    next_button_xpath = "//button[contains(@class, 'ant-btn-primary')]//span[text()='下一步']/parent::button"

    limit_value = "5000"  # 固定額度

    # print("開始設定額度為 5000 ...")

    # === 1️⃣ 找到額度輸入框 ===
    credit_input = wait.until(
        EC.presence_of_element_located((By.XPATH, credit_input_xpath))
    )

    # 讓畫面自動捲到額度欄位
    driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", credit_input)
    time.sleep(0.5)

    # === 2️⃣ 輸入額度 ===
    credit_input.clear()
    credit_input.send_keys(limit_value)
    # print(f"已輸入額度：{limit_value}")

    time.sleep(0.3)

    # === 3️⃣ 按下下一步 ===
    next_button = wait.until(
        EC.element_to_be_clickable((By.XPATH, next_button_xpath))
    )
    next_button.click()
    wait_for_loading(driver)
    # print("已按下下一步（Next）")
    time.sleep(3)

def manufacturers(driver):
    """
    按下一步 → 下滑到確認按鈕 → 按確認
    每次動作 sleep 2 秒
    """

    wait = WebDriverWait(driver, 10)

    next_btn_xpath = "//button[contains(@class, 'ant-btn-primary')]//span[text()='下一步']/parent::button"

    # print("進入廠商階段")

    # === 1️⃣ 按 下一步 ===
    next_btn = wait.until(EC.element_to_be_clickable((By.XPATH, next_btn_xpath)))
    next_btn.click()
    wait_for_loading(driver)
    # print("已按下『下一步』")
    time.sleep(2)

def hold_position(driver):
    """
    按下一步 → 下滑到確認按鈕 → 按確認
    每次動作 sleep 2 秒
    """

    wait = WebDriverWait(driver, 10)

    next_btn_xpath = "//button[contains(@class, 'ant-btn-primary')]//span[text()='下一步']/parent::button"

    # print("進入退水設定")

    # === 1️⃣ 找到下一步按鈕並下滑 ===
    next_btn = wait.until(EC.presence_of_element_located((By.XPATH, next_btn_xpath)))
    driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", next_btn)
    time.sleep(1)

    # === 2️⃣ 等待按鈕可點擊後點擊 ===
    next_btn = wait.until(EC.element_to_be_clickable((By.XPATH, next_btn_xpath)))
    next_btn.click()
    wait_for_loading(driver)
    # print("已按下『下一步』")
    time.sleep(2)

def Table_limit(driver):
    """
    限紅設定流程
    1. 點擊限紅下拉選單並選擇第一個選項
    2. 輸入封頂數值為 0
    3. 點擊下一步
    """

    wait = WebDriverWait(driver, 10)

    # 使用 id 定位下拉選單
    table_limit_xpath = "//input[@id='form_item_betLimitId']"
    cap_xpath = "//input[@id='form_item_topRemain']"
    next_btn_xpath = "//button[contains(@class, 'ant-btn-primary')]//span[text()='下一步']/parent::button"
    cancel_btn_xpath = "//button[contains(@class, 'ant-btn-default')]//span[text()='取 消']/.."

    # print("進入限紅設定階段")

    try:
        # === 1️⃣ 點擊限紅下拉選單 ===
        # 點擊包含選單的 div 容器,而不是 input
        table_limit_xpath = "//div[contains(@class, 'ant-select')][@codefield='betLimitId']"
        table_limit = wait.until(EC.element_to_be_clickable((By.XPATH, table_limit_xpath)))
        
        # 滾動到元素位置
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", table_limit)
        time.sleep(0.5)
        
        table_limit.click()
        # print("已點擊限紅下拉選單")
        time.sleep(1)

        # === 2️⃣ 選擇第一個選項（不管內容是什麼）===
        first_option_xpath = "(//div[contains(@class, 'ant-select-item-option')])[1]"
        first_option = wait.until(EC.element_to_be_clickable((By.XPATH, first_option_xpath)))
        first_option.click()
        # print("已選擇限紅選項：第一個選項")
        time.sleep(1)

        # === 3️⃣ 輸入封頂數值 ===
        cap_input = wait.until(EC.presence_of_element_located((By.XPATH, cap_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", cap_input)
        time.sleep(0.5)
        
        cap_input.clear()
        cap_input.send_keys("0")
        # print("已輸入封頂數值：0")
        time.sleep(0.5)

        # === 4️⃣ 點擊下一步 ===
        next_btn = wait.until(EC.element_to_be_clickable((By.XPATH, next_btn_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", next_btn)
        time.sleep(0.5)
        
        next_btn.click()
        wait_for_loading(driver)
        # print("已按下『下一步』")
        time.sleep(2)

        cancel_btn = wait.until(EC.element_to_be_clickable((By.XPATH, cancel_btn_xpath)))
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", cancel_btn)
        time.sleep(0.5)
        
        cancel_btn.click()
        wait_for_loading(driver)
        # print("已按下『取消』")
        time.sleep(2)

        # print("限紅流程（Table limit）完成")

    except Exception as e:
        print("Table_limit 發生錯誤：", e)

@dataclass
class CommonCreatePlatform:
    key: str
    url: str
    browser_profile: str = "common"
    proxy_profile: str = "common"
    collector: CreationResultCollector = field(default_factory=CreationResultCollector)

    def workflow(self, driver, item) -> None:
        agent_account = item.account_key
        agent_password = account_password(item)
        count = creation_count(item)
        prefix = f"[{agent_account}]"
        self.collector.start(agent_account, count)
        try:
            driver.get(self.url)
            time.sleep(2)
            with print_lock:
                print(Fore.CYAN + f"{prefix} 正在登入..." + Style.RESET_ALL)
            login(driver, agent_account, agent_password)

            writer = AccountTextWriter(desktop_output_path(agent_account))
            writer.initialize(agent_account, agent_password)
            print(Fore.CYAN + f"{prefix} 將創建 {count} 隻帳號" + Style.RESET_ALL)

            for index in range(1, count + 1):
                print(Fore.YELLOW + f"\n{prefix} 開始創建第 {index}/{count} 隻帳號" + Style.RESET_ALL)
                agent_control(driver)
                created_account = create_account(driver)
                print(Fore.GREEN + f"{prefix} 本次創建的帳號：{created_account}" + Style.RESET_ALL)
                set_credit_limit(driver)
                manufacturers(driver)
                hold_position(driver)
                Table_limit(driver)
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


def create_platform(platform: str) -> CommonCreatePlatform:
    if platform == "fin":
        return CommonCreatePlatform(key=platform, url=FIN_URL)
    if platform == "plus":
        return CommonCreatePlatform(key=platform, url=PLUS_URL)
    raise ValueError(f"Common Flow 不支援平台：{platform}")


from __future__ import annotations

import time
from dataclasses import dataclass, field

from colorama import Fore, Style
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from core.logger import PRINT_LOCK as print_lock
from return_points.actions import (
    PartialAdjustmentError,
    ReturnPointsCollector,
    account_password,
    standard_adjustment_plan,
    target_amount,
)

URL = "https://ogwag88.com/#/login"

def login_to_system(driver, username_text, password_text):
    """登入系統"""
    print(Fore.CYAN + "正在導航到登入頁面..." + Style.RESET_ALL)
    
    driver.get(URL)
    driver.maximize_window()
    time.sleep(2)

    print(Fore.CYAN + "正在輸入帳號..." + Style.RESET_ALL)
    # 帳號 XPath: //label[contains(text(),'帳號')]/input[@type='text']
    username = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, "//label[contains(text(),'帳號')]/input[@type='text']"))
    )
    username.click()
    time.sleep(0.5)
    username.clear()
    username.send_keys(username_text)

    print(Fore.CYAN + "正在輸入密碼..." + Style.RESET_ALL)
    # 密碼 XPath: //label[contains(text(),'密碼')]/input[@type='password']
    password = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, "//label[contains(text(),'密碼')]/input[@type='password']"))
    )
    password.click()
    time.sleep(0.5)
    password.clear()
    password.send_keys(password_text)

    print(Fore.CYAN + "正在點擊登入按鈕..." + Style.RESET_ALL)
    # 登入 XPath: //div[@class='button-block']/button[.//span[text()='登入']]
    login = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, "//div[@class='button-block']/button[.//span[text()='登入']]"))
    )
    login.click()

    print(Fore.GREEN + "登入中，請稍候...\n" + Style.RESET_ALL)
    time.sleep(5)

    # 關閉公告彈窗
    try:
        print(Fore.CYAN + "檢查是否有公告彈窗..." + Style.RESET_ALL)
        close_button = WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable((By.XPATH, "//button[.//span[text()='確 認']]"))
        )
        close_button.click()
        print(Fore.GREEN + "已關閉公告彈窗" + Style.RESET_ALL)
        time.sleep(1)
    except:
        print(Fore.YELLOW + "未發現公告彈窗或已關閉" + Style.RESET_ALL)

    try:
        current_url = driver.current_url
        print(Fore.GREEN + f"當前頁面: {current_url}" + Style.RESET_ALL)
        print(Fore.GREEN + "登入成功！" + Style.RESET_ALL)
    except Exception as e:
        print(Fore.RED + f"瀏覽器連接已斷開: {e}" + Style.RESET_ALL)
        raise

def navigate_to_member_management(driver):
    """導航到會員管理頁面"""
    try:
        # 先嘗試找側邊選單，如果選單未打開則點擊按鈕打開
        try:
            print(Fore.CYAN + "檢查側邊選單狀態..." + Style.RESET_ALL)
            # 檢查選單項目是否可見
            management_menu = driver.find_element(By.XPATH, "//a[@class='memberSpan' and @id='/management']")
            if not management_menu.is_displayed():
                raise Exception("選單未打開")
            # print(Fore.GREEN + "側邊選單已打開" + Style.RESET_ALL)
        except:
            print(Fore.CYAN + "側邊選單未打開，正在點擊打開按鈕..." + Style.RESET_ALL)
            sidebar_button = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(@class, 'sidebar-back-icon')]"))
            )
            sidebar_button.click()
            # print(Fore.GREEN + "已點擊側邊選單按鈕" + Style.RESET_ALL)
            time.sleep(2)
        
        print(Fore.CYAN + "正在點擊「管理」..." + Style.RESET_ALL)
        
        # 點擊「管理」選單
        management_menu = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, "//a[@class='memberSpan' and @id='/management']"))
        )
        management_menu.click()
        # print(Fore.GREEN + "已點擊「管理」" + Style.RESET_ALL)
        time.sleep(2)
        
        print(Fore.CYAN + "正在點擊「當前帳號」..." + Style.RESET_ALL)
        
        # 點擊當前帳號的樹狀節點
        current_account_node = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, "//div[@class='tree-view']//div[contains(@class, 'node-label') and contains(@class, 'active')]"))
        )
        current_account_node.click()
        # print(Fore.GREEN + "已點擊「當前帳號」" + Style.RESET_ALL)s
        time.sleep(2)

        print(Fore.CYAN + "正在收起帳號側邊樹..." + Style.RESET_ALL)
        agent_back_button = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'agentBack')]"))
        )
        agent_back_button.click()
        time.sleep(2)

        print(Fore.CYAN + "正在收起外層側邊樹..." + Style.RESET_ALL)
        row_button = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, "/html/body/div/div/div/div[4]/div[1]/button[4]"))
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
        print(Fore.RED + f"導航到會員管理失敗 ({type(e).__name__}): {e}" + Style.RESET_ALL)
        raise

def process_member_balances(driver, password, target_amount=5000):
    """處理所有會員餘額，根據廠商餘額計算調整金額"""
    all_success = True
    try:
        # 定義目標範圍
        min_target = target_amount - 50
        max_target = target_amount + 49
        print(Fore.CYAN + f"\n開始處理會員餘額" + Style.RESET_ALL)
        print(Fore.CYAN + f"目標金額: {target_amount}" + Style.RESET_ALL)
        print(Fore.CYAN + f"允許範圍: {min_target} ~ {max_target}" + Style.RESET_ALL)
        print(Fore.YELLOW + f"只要餘額在此範圍內就不調整" + Style.RESET_ALL)
        time.sleep(2)
        
        # 找到所有會員行（新版使用 tab-item）
        member_rows = driver.find_elements(By.XPATH, 
            "//div[contains(@class, 'tab-content') and contains(@class, 'pc')]//div[contains(@class, 'tab-item')]")
        
        total_rows = len(member_rows)
        # 所有行都是會員，沒有代理
        total_members = total_rows
        print(Fore.GREEN + f"找到 {total_members} 個會員帳號" + Style.RESET_ALL)
        
        # 從第1筆開始處理（所有都是會員）
        for index in range(1, total_rows + 1):
            try:
                # 使用新版 XPath 定位餘額（額度）
                balance_xpath = f"(//div[contains(@class, 'tab-content') and contains(@class, 'pc')]//div[contains(@class, 'tab-item')])[{index}]//div[contains(@class, 'column-quota')]//p[contains(@class, 'ms-1')]"
                # 新版可能沒有廠商餘額顯示，先保留嘗試查找的邏輯
                vendor_balance_xpath = f"(//div[contains(@class, 'tab-content') and contains(@class, 'pc')]//div[contains(@class, 'tab-item')])[{index}]//div[contains(@class, 'my-table-cell') and .//div[text()='廠商餘額']]//span[1]"
                # 存入按鈕 XPath（用於增加餘額）
                deposit_button_xpath = f"(//div[contains(@class, 'tab-content') and contains(@class, 'pc')]//div[contains(@class, 'tab-item')])[{index}]//div[contains(@class, 'column-actions')]//button[contains(., '存入')]"
                # 提取按鈕 XPath（用於減少餘額）
                withdraw_button_xpath = f"(//div[contains(@class, 'tab-content') and contains(@class, 'pc')]//div[contains(@class, 'tab-item')])[{index}]//div[contains(@class, 'column-actions')]//button[contains(., '提取')]"
                
                # 會員編號就是 index
                member_number = index
                print(Fore.CYAN + f"\n處理第 {member_number}/{total_members} 個會員" + Style.RESET_ALL)
                
                # 獲取餘額（新版：額度欄位）
                balance_element = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, balance_xpath))
                )
                balance_text = balance_element.text.strip().replace(',', '')
                
                # 嘗試獲取廠商餘額（新版可能沒有此欄位）
                vendor_balance_text = "0"
                try:
                    vendor_balance_element = WebDriverWait(driver, 3).until(
                        EC.presence_of_element_located((By.XPATH, vendor_balance_xpath))
                    )
                    vendor_balance_text = vendor_balance_element.text.strip().replace(',', '')
                except:
                    # 新版頁面可能沒有廠商餘額欄位，使用預設值 0
                    pass
                
                # 檢查是否為空字串
                if not balance_text or not vendor_balance_text:
                    all_success = False
                    print(Fore.YELLOW + f"餘額資訊不完整，跳過" + Style.RESET_ALL)
                    continue
                
                current_balance = float(balance_text)
                vendor_balance = float(vendor_balance_text)
                
                # 四捨五入到整數，避免小數點造成尾數問題
                current_balance = round(current_balance)
                
                print(Fore.YELLOW + f"餘額: {current_balance:,.0f}" + Style.RESET_ALL)
                print(Fore.YELLOW + f"廠商餘額: {vendor_balance:,.2f}" + Style.RESET_ALL)
                
                # 判斷是否在遊戲中：如果餘額為0但廠商餘額有錢
                if current_balance == 0 and vendor_balance > 0:
                    print(Fore.YELLOW + "⚠ 帳號在遊戲中（餘額為0但廠商餘額有錢），跳過調整" + Style.RESET_ALL)
                    continue
                
                # 檢查餘額是否已在目標範圍內
                if min_target <= current_balance <= max_target:
                    print(Fore.GREEN + f"✓ 餘額 {current_balance:,.0f} 已在範圍內 ({min_target}~{max_target})，跳過調整" + Style.RESET_ALL)
                    continue
                
                # 計算目標金額：根據當前餘額的十位個位來決定
                plan = standard_adjustment_plan(current_balance, target_amount)
                tens_ones = current_balance % 100  # 取十位和個位
                actual_target = plan.actual_target
                
                print(Fore.YELLOW + f"當前十位個位: {tens_ones}" + Style.RESET_ALL)
                print(Fore.YELLOW + f"計算目標金額: {actual_target}" + Style.RESET_ALL)
                
                # 基於餘額本身計算需要調整的金額
                adjustment = plan.adjustment
                
                print(Fore.YELLOW + f"需要調整: {adjustment:+.2f}" + Style.RESET_ALL)
                
                # 根據需要增加或減少來點擊對應的按鈕
                if adjustment > 0:
                    # 需要增加餘額，點擊「存入」按鈕
                    print(Fore.CYAN + "點擊「存入」按鈕" + Style.RESET_ALL)
                    action_button = WebDriverWait(driver, 10).until(
                        EC.element_to_be_clickable((By.XPATH, deposit_button_xpath))
                    )
                    action_button.click()
                    print(Fore.GREEN + "已點擊「存入」按鈕" + Style.RESET_ALL)
                    time.sleep(2)
                else:
                    # 需要減少餘額，點擊「提取」按鈕
                    print(Fore.CYAN + "點擊「提取」按鈕" + Style.RESET_ALL)
                    action_button = WebDriverWait(driver, 10).until(
                        EC.element_to_be_clickable((By.XPATH, withdraw_button_xpath))
                    )
                    action_button.click()
                    print(Fore.GREEN + "已點擊「提取」按鈕" + Style.RESET_ALL)
                    time.sleep(2)
                
                # 等待金額輸入框出現（新版彈出表單）
                print(Fore.CYAN + "等待金額輸入框準備就緒..." + Style.RESET_ALL)
                amount_input = WebDriverWait(driver, 15).until(
                    EC.visibility_of_element_located((By.XPATH, '//input[@data-v-bf5e9f04 and @type="text"]'))
                )
                time.sleep(1)
                
                # 清空並輸入金額
                amount_input.click()
                time.sleep(0.5)
                amount_input.clear()
                time.sleep(0.5)
                amount_input.send_keys(str(abs(int(adjustment))))
                print(Fore.GREEN + f"已輸入調整金額: {abs(int(adjustment))}" + Style.RESET_ALL)
                time.sleep(1)
                
                # 輸入代理密碼
                print(Fore.CYAN + "正在輸入代理密碼..." + Style.RESET_ALL)
                password_input = WebDriverWait(driver, 10).until(
                    EC.visibility_of_element_located((By.XPATH, '//input[@data-v-bf5e9f04 and @type="password"]'))
                )
                password_input.click()
                time.sleep(0.5)
                password_input.clear()
                time.sleep(0.5)
                password_input.send_keys(password)
                print(Fore.GREEN + "已輸入代理密碼" + Style.RESET_ALL)
                time.sleep(1)
                
                # 點擊送出按鈕
                submit_button = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[@data-v-bf5e9f04 and contains(@class, 'primary-button') and text()='送出']"))
                )
                submit_button.click()
                print(Fore.GREEN + f"已點擊送出，餘額將更新為 {actual_target:,.2f}" + Style.RESET_ALL)
                time.sleep(2)
                
                # 等待並關閉可能出現的彈窗（包括成功提示或錯誤提示）
                try:
                    # 等待彈窗消失或關閉按鈕出現
                    time.sleep(1)
                    # 檢查是否有關閉按鈕並點擊
                    close_buttons = driver.find_elements(By.XPATH, 
                        "//button[contains(@class, 'ant-modal-close') or .//span[contains(@class, 'anticon-close')]]")
                    for close_btn in close_buttons:
                        try:
                            if close_btn.is_displayed():
                                close_btn.click()
                                time.sleep(1)
                        except:
                            pass
                    # 按 ESC 鍵關閉彈窗
                    from selenium.webdriver.common.keys import Keys
                    driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
                    time.sleep(1)
                except:
                    pass
                
                print(Fore.GREEN + f"✓ 第 {member_number} 個會員處理完成" + Style.RESET_ALL)
                
            except Exception as e:
                all_success = False
                print(Fore.RED + f"處理第 {member_number} 個會員時發生錯誤: {e}" + Style.RESET_ALL)
                continue
        
        print(Fore.GREEN + f"\n所有會員餘額處理完成！" + Style.RESET_ALL)
        return all_success
        
    except Exception as e:
        print(Fore.RED + f"處理會員餘額時發生錯誤: {e}" + Style.RESET_ALL)
        raise

@dataclass
class WljReturnPlatform:
    key: str = "wlj"
    browser_profile: str = "wlj"
    proxy_profile: str = "wlj"
    collector: ReturnPointsCollector = field(default_factory=ReturnPointsCollector)

    def workflow(self, driver, item) -> None:
        username = item.account_key
        password = account_password(item)
        target = target_amount(item)
        self.collector.start(username, target)
        adjustment_started = False
        try:
            with print_lock:
                print(Fore.YELLOW + f"[{username}] 開始處理 | 目標金額: {target}" + Style.RESET_ALL)
            login_to_system(driver, username, password)
            navigate_to_member_management(driver)
            time.sleep(3)
            adjustment_started = True
            completed = process_member_balances(
                driver,
                password,
                target_amount=target,
            )
            if completed is False:
                error = PartialAdjustmentError("部分會員調整未完成或無法確認")
                self.collector.fail(username, error, partial=True)
                raise error
            self.collector.finish(username)
        except PartialAdjustmentError:
            raise
        except Exception as error:
            self.collector.fail(username, error, partial=adjustment_started)
            raise

    def print_summary(self) -> None:
        for item in self.collector.snapshot():
            print(f"[{item.login_account}] 目標 {item.requested_target}：{item.status}")


def create_platform(platform: str) -> WljReturnPlatform:
    if platform != "wlj":
        raise ValueError(f"WLJ 回分模組不支援平台：{platform}")
    return WljReturnPlatform()


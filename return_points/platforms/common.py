from __future__ import annotations

import time
import traceback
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
from return_points.actions import (
    PartialAdjustmentError,
    ReturnPointsCollector,
    account_password,
    standard_adjustment_plan,
    target_amount,
)

URL = "https://admin.fin88.app"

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

def close_announcement_popup(driver, wait_seconds=3.0):
    """點擊公告彈窗中的「確認」按鈕，讓網站正常處理關閉事件。"""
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

def login_to_system(driver, username_text, password_text):
    """登入系統"""
    print(Fore.CYAN + "正在導航到登入頁面..." + Style.RESET_ALL)
    
    driver.get(URL)
    driver.maximize_window()
    time.sleep(2)

    print(Fore.CYAN + "正在輸入帳號..." + Style.RESET_ALL)
    # 帳號 XPath: //input[@id="form_item_account"]
    username = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, '//input[@id="form_item_account"]'))
    )
    username.click()
    time.sleep(0.5)
    username.clear()
    username.send_keys(username_text)

    print(Fore.CYAN + "正在輸入密碼..." + Style.RESET_ALL)
    # 密碼 XPath: //input[@id="form_item_password"]
    password = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, '//input[@id="form_item_password"]'))
    )
    password.click()
    time.sleep(0.5)
    password.clear()
    password.send_keys(password_text)

    print(Fore.CYAN + "正在點擊登入按鈕..." + Style.RESET_ALL)
    # 登入 XPath: //button/span[text()='登 錄']/parent::button
    login = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, "//button/span[text()='登 錄']/parent::button"))
    )
    login.click()
    wait_for_loading(driver)

    print(Fore.GREEN + "登入中，請稍候...\n" + Style.RESET_ALL)
    time.sleep(5)

    # 透過原生點擊關閉公告，讓網站正常收到「確認」事件
    print(Fore.CYAN + "檢查是否有公告彈窗..." + Style.RESET_ALL)
    closed_count = close_announcement_popup(driver)
    if closed_count:
        pass    # 如果有公告彈窗，繼續關閉
        #print(Fore.GREEN + f"關閉 {closed_count} 個公告彈窗" + Style.RESET_ALL)
    else:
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
        print(Fore.CYAN + "正在點擊「下線代理管理」..." + Style.RESET_ALL)
        
        # 點擊「下線代理管理」
        agent_management = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, "//span[contains(@class, 'vben-simple-menu-sub-title') and text()='下線代理管理']"))
        )
        agent_management.click()
        print(Fore.GREEN + "已點擊「下線代理管理」" + Style.RESET_ALL)

        member_management_xpath = (
            "//label[contains(@class, 'ant-radio-button-wrapper')]"
            "//span[text()='會員管理']"
        )
        print(Fore.YELLOW + "等待驗證完成與會員管理頁面載入..." + Style.RESET_ALL)
        WebDriverWait(driver, 180).until(
            EC.presence_of_element_located((By.XPATH, member_management_xpath))
        )   

        # print(Fore.CYAN + "正在點擊「會員管理」..." + Style.RESET_ALL)
        
        # 點擊「會員管理」單選按鈕
        member_management = WebDriverWait(driver, 180).until(
            EC.element_to_be_clickable((By.XPATH, member_management_xpath))
        )
        member_management.click()
        # print(Fore.GREEN + "已點擊「會員管理」" + Style.RESET_ALL)
        time.sleep(2)
        
        print(Fore.GREEN + "成功進入會員管理頁面！" + Style.RESET_ALL)
        
    except Exception as e:
        print(Fore.RED + f"導航到會員管理失敗: {e}" + Style.RESET_ALL)
        raise

def process_member_balances(driver, target_amount=5000):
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
        wait_for_loading(driver)

        # 抓所有列
        all_rows = driver.find_elements(
            By.XPATH,
            "//div[contains(@class, 'my-table-row-box')]//div[contains(@class, 'my-table-row')]"
        )

        print(Fore.YELLOW + f"總共抓到 {len(all_rows)} 列資料" + Style.RESET_ALL)

        # 過濾出真正會員列
        member_rows = []
        for i, row in enumerate(all_rows, start=1):
            try:
                row_text = row.text.strip().replace("\n", " | ")

                print(Fore.CYAN + f"第 {i} 列內容：{row_text}" + Style.RESET_ALL)

                # 跳過空白列
                if not row_text.strip():
                    # print(Fore.YELLOW + f"第 {i} 列是空白列，跳過" + Style.RESET_ALL)
                    continue

                # 跳過代理列
                if "代理層級" in row_text:
                    # print(Fore.YELLOW + f"第 {i} 列是代理列，跳過" + Style.RESET_ALL)
                    continue

                # 只保留真正會員列
                if "會員帳號/複製帳號" in row_text:
                    member_rows.append(row)
                    # print(Fore.GREEN + f"第 {i} 列是會員列，加入處理清單" + Style.RESET_ALL)
                else:
                    print(Fore.YELLOW + f"第 {i} 列不是會員列，跳過" + Style.RESET_ALL)

            except Exception as e:
                all_success = False
                print(Fore.RED + f"分析第 {i} 列失敗: {e}" + Style.RESET_ALL)

        print(Fore.GREEN + f"\n過濾後共有 {len(member_rows)} 個會員需要處理" + Style.RESET_ALL)

        # 開始處理會員
        for member_number, row in enumerate(member_rows, start=1):
            try:
                print(Fore.CYAN + f"\n處理第 {member_number}/{len(member_rows)} 個會員" + Style.RESET_ALL)

                row_text = row.text.strip().replace("\n", " | ")

                # 從當前列抓餘額
                balance_element = row.find_element(
                    By.XPATH,
                    ".//div[contains(@class, 'my-table-cell') and .//div[@class='label' and text()='餘額']]//button/span"
                )
                balance_text = balance_element.text.strip().replace(',', '')

                # 從當前列抓廠商餘額
                vendor_balance_element = row.find_element(
                    By.XPATH,
                    ".//div[contains(@class, 'my-table-cell') and .//div[@class='label' and text()='廠商餘額']]//div[contains(@class, 'flex')]/span[1]"
                )
                vendor_balance_text = vendor_balance_element.text.strip().replace(',', '')

                # 從當前列抓餘額按鈕
                balance_button = row.find_element(
                    By.XPATH,
                    ".//div[contains(@class, 'my-table-cell') and .//div[@class='label' and text()='餘額']]//button"
                )

                if not balance_text or not vendor_balance_text:
                    all_success = False
                    print(Fore.YELLOW + "餘額資訊不完整，跳過" + Style.RESET_ALL)
                    continue

                current_balance = float(balance_text)
                vendor_balance = float(vendor_balance_text)
                
                # 四捨五入到整數，避免小數點造成尾數問題
                current_balance = round(current_balance)

                print(Fore.YELLOW + f"餘額: {current_balance:,.0f}" + Style.RESET_ALL)
                print(Fore.YELLOW + f"廠商餘額: {vendor_balance:,.2f}" + Style.RESET_ALL)

                # 在遊戲中就跳過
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

                # 點擊餘額按鈕
                driver.execute_script("arguments[0].click();", balance_button)
                wait_for_loading(driver)
                print(Fore.GREEN + "已點擊餘額按鈕" + Style.RESET_ALL)
                time.sleep(2)

                # 增減選擇
                if adjustment > 0:
                    print(Fore.CYAN + "選擇增加餘額選項" + Style.RESET_ALL)
                    add_radio = WebDriverWait(driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, '//input[@type="radio" and @value="1"]'))
                    )
                    driver.execute_script("arguments[0].click();", add_radio)
                else:
                    print(Fore.CYAN + "選擇減少餘額選項" + Style.RESET_ALL)
                    subtract_radio = WebDriverWait(driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, '//input[@type="radio" and @value="2"]'))
                    )
                    driver.execute_script("arguments[0].click();", subtract_radio)

                wait_for_loading(driver)
                time.sleep(2)

                # 輸入金額
                amount_input = WebDriverWait(driver, 15).until(
                    EC.visibility_of_element_located((By.XPATH, '//input[@id="form_item_amount"]'))
                )
                WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, '//input[@id="form_item_amount"]'))
                )

                amount_input.click()
                time.sleep(0.5)
                amount_input.clear()
                time.sleep(0.5)
                amount_input.send_keys(str(abs(int(adjustment))))
                print(Fore.GREEN + f"已輸入調整金額: {abs(int(adjustment))}" + Style.RESET_ALL)
                time.sleep(1)

                # 點擊保存
                save_button = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[contains(@class, 'ant-btn-primary')]//span[text()='保存']"))
                )
                save_button.click()
                wait_for_loading(driver)
                print(Fore.GREEN + f"已點擊保存，餘額將更新為 {actual_target:,.0f}" + Style.RESET_ALL)
                time.sleep(2)

                # 嘗試關閉彈窗
                try:
                    close_buttons = driver.find_elements(
                        By.XPATH,
                        "//button[contains(@class, 'ant-modal-close') or .//span[contains(@class, 'anticon-close')]]"
                    )
                    for close_btn in close_buttons:
                        try:
                            if close_btn.is_displayed():
                                close_btn.click()
                                time.sleep(1)
                        except:
                            pass
                except:
                    pass

                print(Fore.GREEN + f"✓ 第 {member_number} 個會員處理完成" + Style.RESET_ALL)

            except Exception as e:
                all_success = False
                import traceback
                print(Fore.RED + f"處理第 {member_number} 個會員時發生錯誤" + Style.RESET_ALL)
                print(Fore.RED + f"錯誤型別: {type(e).__name__}" + Style.RESET_ALL)
                print(Fore.RED + f"錯誤內容: {repr(e)}" + Style.RESET_ALL)
                traceback.print_exc()
                continue

        print(Fore.GREEN + "\n所有會員餘額處理完成！" + Style.RESET_ALL)
        return all_success

    except Exception as e:
        print(Fore.RED + f"處理會員餘額時發生錯誤: {e}" + Style.RESET_ALL)
        raise

@dataclass
class CommonReturnPlatform:
    key: str = "fin"
    browser_profile: str = "common"
    proxy_profile: str = "common"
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
            completed = process_member_balances(driver, target_amount=target)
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


def create_platform(platform: str) -> CommonReturnPlatform:
    if platform != "fin":
        raise ValueError(f"FIN 回分模組不支援平台：{platform}")
    return CommonReturnPlatform()


from __future__ import annotations

import time
from dataclasses import dataclass, field
from urllib.parse import urljoin

import cv2
import ddddocr
import numpy as np
import requests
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

URL = "https://v9zu133441.cj1831.com/agent/sign/in"
BASE_URL = "https://v9zu133441.cj1831.com"

def recognize_captcha(driver, max_retries=3):
    """識別驗證碼並返回識別結果，失敗時自動刷新驗證碼
    
    參數:
        driver: Selenium WebDriver 實例
        max_retries: 最大重試次數（默認3次）
    
    回傳:
        識別出的驗證碼文字，失敗返回 None
    """
    for attempt in range(max_retries):
        try:
            # print(f"正在獲取驗證碼圖片... (嘗試 {attempt + 1}/{max_retries})")
            
            # 等待驗證碼圖片載入
            captcha_img = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, '//img[@alt="captchaCode"]'))
            )
            
            # 獲取圖片的 src 屬性
            img_src = captcha_img.get_attribute('src')
            
            # 如果是相對路徑，構建完整 URL
            if img_src.startswith('/'):
                img_url = urljoin(BASE_URL, img_src)
            else:
                img_url = img_src
            
            # 獲取當前 cookies 用於請求
            cookies = driver.get_cookies()
            session = requests.Session()
            for cookie in cookies:
                session.cookies.set(cookie['name'], cookie['value'])
            
            # 下載驗證碼圖片
            response = session.get(img_url, timeout=10)
            if response.status_code != 200:
                print("驗證碼圖片下載失敗，準備刷新...")
                if attempt < max_retries - 1:
                    # 點擊驗證碼圖片刷新
                    captcha_img.click()
                    time.sleep(1)
                    continue
                return None
            
            # 將圖片轉換為 OpenCV 格式
            img_array = np.frombuffer(response.content, np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
            
            if img is None:
                print("驗證碼圖片解析失敗，準備刷新...")
                if attempt < max_retries - 1:
                    captcha_img.click()
                    time.sleep(1)
                    continue
                return None
            
            # 使用 ddddocr 進行識別
            ocr = ddddocr.DdddOcr(show_ad=False)
            _, img_encoded = cv2.imencode('.png', img)
            img_bytes = img_encoded.tobytes()
            captcha_text = ocr.classification(img_bytes)
            captcha_text = captcha_text.strip()
            # 只保留數字
            captcha_text = ''.join(filter(str.isdigit, captcha_text))
            
            # 驗證必須是5位數字
            if captcha_text and len(captcha_text) == 5:
                print(f"驗證碼識別結果: {captcha_text}")
                return captcha_text
            else:
                if captcha_text:
                    print(f"驗證碼格式不正確（需要5位數字，實際: {len(captcha_text)}位）: {captcha_text}")
                else:
                    print("未能識別出驗證碼")
                
                # 如果還有重試機會，點擊驗證碼圖片刷新
                if attempt < max_retries - 1:
                    print("點擊驗證碼圖片刷新...")
                    captcha_img.click()
                    time.sleep(1)
                    continue
                
                return None
                
        except Exception as e:
            print(f"驗證碼識別發生錯誤: {e}")
            if attempt < max_retries - 1:
                print("準備重試...")
                time.sleep(1)
                continue
            return None
    
    return None

def close_announcement_popup(driver, wait_seconds=3.0):
    """逐一點擊可見的公告按鈕，直到所有公告都關閉或等待逾時。"""
    closed_count = 0
    deadline = time.monotonic() + wait_seconds
    close_button_xpath = (
        "//button["
        "contains(concat(' ', normalize-space(@class), ' '), ' btn-next ')"
        " or (contains(concat(' ', normalize-space(@class), ' '), ' btn-primary ')"
        " and contains(translate(normalize-space(.), ' ', ''), '我知道了'))"
        " or .//span[translate(normalize-space(.), ' ', '')='確認']"
        " or contains(translate(normalize-space(.), ' ', ''), '確認')"
        " or contains(translate(normalize-space(.), ' ', ''), '關閉')"
        "]"
    )

    def find_visible_close_button(current_driver):
        buttons = current_driver.find_elements(By.XPATH, close_button_xpath)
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
            close_button = WebDriverWait(
                driver,
                min(0.75, max(remaining, 0.1)),
                poll_frequency=0.1,
            ).until(find_visible_close_button)
        except TimeoutException:
            continue

        try:
            close_button.click()
            closed_count += 1

            remaining = deadline - time.monotonic()
            if remaining > 0:
                try:
                    WebDriverWait(
                        driver,
                        min(1.0, remaining),
                        poll_frequency=0.1,
                    ).until(lambda _: button_is_closed(close_button))
                except TimeoutException:
                    pass
        except (ElementClickInterceptedException, StaleElementReferenceException):
            time.sleep(0.2)
        except Exception as error:
            print(f"點擊公告關閉按鈕時出錯（可忽略）: {error}")
            break

    return closed_count

def login_to_system(driver, username_text, password_text, retry_count=0, max_retries=3):
    """登入系統（支持驗證碼錯誤重試）"""
    if retry_count == 0:
        print(Fore.CYAN + "正在導航到登入頁面..." + Style.RESET_ALL)
        driver.get(URL)
        driver.maximize_window()
        time.sleep(2)

    error_message_xpath = "//div[contains(@class, 'error-message') and contains(., '驗證碼不正確')]"
    account_xpath = '//input[@id="account"]'
    password_xpath = '//input[@id="password"]'
    captcha_xpath = '//input[@id="captchaCode"]'
    login_button_xpath = '//button[@type="submit" and contains(@class, "agent-submit-btn")]'

    for attempt in range(retry_count, max_retries + 1):
        if attempt > 0:
            print(Fore.YELLOW + f"正在重試登入... (第 {attempt}/{max_retries} 次)" + Style.RESET_ALL)

        username = WebDriverWait(driver, 30).until(
            EC.element_to_be_clickable((By.XPATH, account_xpath))
        )
        username.clear()
        username.send_keys(username_text)

        password = WebDriverWait(driver, 30).until(
            EC.element_to_be_clickable((By.XPATH, password_xpath))
        )
        password.clear()
        password.send_keys(password_text)

        captcha = WebDriverWait(driver, 30).until(
            EC.element_to_be_clickable((By.XPATH, captcha_xpath))
        )
        captcha.click()
        time.sleep(0.5)

        captcha_text = recognize_captcha(driver, max_retries=3)
        if captcha_text:
            captcha.clear()
            captcha.send_keys(captcha_text)
            print(Fore.GREEN + f"已自動輸入驗證碼: {captcha_text}" + Style.RESET_ALL)
            time.sleep(1)
        else:
            print(Fore.YELLOW + "自動識別失敗，請手動查看並確認驗證碼..." + Style.RESET_ALL)
            input(Fore.YELLOW + "請在瀏覽器中手動輸入驗證碼，完成後按 Enter 繼續..." + Style.RESET_ALL)

        print(Fore.CYAN + "正在點擊登入按鈕..." + Style.RESET_ALL)
        login_button = WebDriverWait(driver, 30).until(
            EC.element_to_be_clickable((By.XPATH, login_button_xpath))
        )
        login_button.click()

        # 先等登入頁消失，避免把上一輪殘留的驗證碼錯誤當成本輪失敗。
        try:
            WebDriverWait(driver, 8).until(
                lambda current_driver: (
                    "/agent/sign/in" not in current_driver.current_url
                    or not any(
                        element.is_displayed()
                        for element in current_driver.find_elements(By.XPATH, account_xpath)
                    )
                )
            )
            print(Fore.GREEN + "登入成功，繼續下一步..." + Style.RESET_ALL)
            break
        except TimeoutException:
            pass

        # 仍停在登入頁，而且有驗證碼錯誤，才進行下一次重試。
        try:
            WebDriverWait(driver, 1).until(
                EC.visibility_of_element_located((By.XPATH, error_message_xpath))
            )
        except TimeoutException as error:
            raise RuntimeError("登入失敗，但頁面沒有顯示驗證碼錯誤") from error

        print(Fore.RED + "⚠️ 驗證碼不正確，準備重新嘗試..." + Style.RESET_ALL)
        if attempt >= max_retries:
            raise RuntimeError(f"已達到最大重試次數 ({max_retries})，放棄登入")

        try:
            driver.find_element(By.XPATH, '//img[@alt="captchaCode"]').click()
        except Exception:
            pass
        time.sleep(1)

    print(Fore.GREEN + "登入中，請稍候...\n" + Style.RESET_ALL)
    time.sleep(3)

    # 透過原生點擊逐一關閉公告，讓網站正常收到關閉事件
    closed_count = close_announcement_popup(driver)
    if not closed_count:
        print("未發現公告彈窗或已關閉")

    try:
        # current_url = driver.current_url
        # print(Fore.GREEN + f"當前頁面: {current_url}" + Style.RESET_ALL)
        print(Fore.GREEN + "登入成功！" + Style.RESET_ALL)
        return True
    except Exception as e:
        print(Fore.RED + f"瀏覽器連接已斷開: {e}" + Style.RESET_ALL)
        raise

def navigate_to_member_management(driver):
    """導航到會員管理頁面"""
    try:
        print(Fore.CYAN + "正在點擊「會員管理」..." + Style.RESET_ALL)

        driver.switch_to.default_content()
        # 點擊「會員管理」
        member_btn_xpath = "//a[@data-index='my-user']//span[normalize-space()='會員管理']"
        member_btn = WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.XPATH, member_btn_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", member_btn)
        time.sleep(1)
        member_btn = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, member_btn_xpath))
        )
        member_btn.click()
        print(Fore.GREEN + "已點擊「會員管理」" + Style.RESET_ALL)

        # 等待會員管理分頁 tab 激活（同 create_account 做法）
        driver.switch_to.default_content()
        tab_xpath = (
            "//a[contains(@class,'active') "
            "and contains(@class,'J_menuTab') "
            "and @data-id='/agent/user/my-user-search']"
        )
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.XPATH, tab_xpath))
        )
        print(Fore.GREEN + "會員管理頁面已載入" + Style.RESET_ALL)
        time.sleep(3)

    except Exception as e:
        print(Fore.RED + f"導航到會員管理失敗: {e}" + Style.RESET_ALL)
        raise

def _switch_to_content_iframe(driver):
    """切換到頁面內容 iframe"""
    driver.switch_to.default_content()
    iframe = WebDriverWait(driver, 20).until(
        EC.presence_of_element_located((By.XPATH, "//iframe"))
    )
    driver.switch_to.frame(iframe)

def process_member_balances(driver, target_amount=5000):
    """處理所有會員餘額，從 iframe 表格讀取餘額，點擊編輯後直接修改"""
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

        # 遍歷所有 iframe，找到含 w0-table 的那一個（用索引避免 stale element）
        table_xpath = "//table[@id='w0-table']/tbody/tr"
        driver.switch_to.default_content()
        num_iframes = len(driver.find_elements(By.TAG_NAME, "iframe"))
        found_iframe = False
        for i in range(num_iframes):
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(i)
                WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, table_xpath))
                )
                found_iframe = True
                break
            except TimeoutException:
                continue

        if not found_iframe:
            raise TimeoutException("在所有 iframe 中找不到會員列表表格")

        rows = driver.find_elements(By.XPATH, table_xpath)
        total_members = len(rows)
        print(Fore.GREEN + f"找到 {total_members} 個會員帳號" + Style.RESET_ALL)

        # 先收集所有 (member_id, balance_text)，避免後續 stale element
        member_data = []
        for row in rows:
            try:
                member_id = row.get_attribute('data-key')
                cells = row.find_elements(By.TAG_NAME, 'td')
                # 賬戶餘額為第 8 欄（index=7）
                balance_text = cells[7].text.strip().replace(',', '')
                member_data.append((member_id, balance_text))
            except Exception as e:
                all_success = False
                print(Fore.RED + f"讀取會員資料失敗: {e}" + Style.RESET_ALL)

        # 切回主頁面，準備逐一進入編輯
        driver.switch_to.default_content()

        for member_number, (member_id, balance_text) in enumerate(member_data, start=1):
            print(Fore.CYAN + f"\n處理第 {member_number}/{total_members} 個會員 (ID: {member_id})" + Style.RESET_ALL)

            if not balance_text:
                all_success = False
                print(Fore.YELLOW + "餘額資訊不完整，跳過" + Style.RESET_ALL)
                continue

            try:
                current_balance = round(float(balance_text))
            except ValueError:
                all_success = False
                print(Fore.YELLOW + f"餘額格式錯誤: {balance_text}，跳過" + Style.RESET_ALL)
                continue

            print(Fore.YELLOW + f"餘額: {current_balance:,.0f}" + Style.RESET_ALL)

            # 檢查餘額是否已在目標範圍內
            if min_target <= current_balance <= max_target:
                print(Fore.GREEN + f"✓ 餘額已在範圍內 ({min_target}~{max_target})，跳過調整" + Style.RESET_ALL)
                continue

            # 計算目標金額：保留十位個位，替換千百位
            plan = standard_adjustment_plan(current_balance, target_amount)
            tens_ones = current_balance % 100
            actual_target = plan.actual_target

            print(Fore.YELLOW + f"當前十位個位: {tens_ones}" + Style.RESET_ALL)
            print(Fore.YELLOW + f"計算目標金額: {actual_target}" + Style.RESET_ALL)

            try:
                adjustment = plan.adjustment

                # ==================================================
                # 遍歷所有 iframe，找到上下分按鈕並點擊
                # ==================================================
                edit_xpath = (
                    f"//tr[@data-key='{member_id}']"
                    f"//a[contains(@class,'J_menuItem') and contains(@class,'btn-primary') and contains(text(),'上下分')]"
                )
                edit_btn = None
                driver.switch_to.default_content()
                num_iframes = len(driver.find_elements(By.TAG_NAME, "iframe"))
                for i in range(num_iframes):
                    try:
                        driver.switch_to.default_content()
                        driver.switch_to.frame(i)
                        edit_btn = WebDriverWait(driver, 10).until(
                            EC.element_to_be_clickable((By.XPATH, edit_xpath))
                        )
                        break
                    except TimeoutException:
                        continue

                if edit_btn is None:
                    raise TimeoutException(f"找不到會員 {member_id} 的上下分按鈕")

                driver.execute_script("arguments[0].click();", edit_btn)
                # 點完後將畫面捲回正中間，避免因按鈕在左側導致畫面偏移
                driver.execute_script("window.scrollTo(document.body.scrollWidth / 2, window.scrollY);")
                print(Fore.GREEN + "已點擊上下分按鈕" + Style.RESET_ALL)
                time.sleep(3)

                # ==================================================
                # 上下分頁面載入後，遍歷 iframe 找分配額度輸入框
                # ==================================================
                point_xpath = "//input[@placeholder='請輸入分配額度']"
                point_input = None
                driver.switch_to.default_content()
                num_iframes = len(driver.find_elements(By.TAG_NAME, "iframe"))
                for i in range(num_iframes):
                    try:
                        driver.switch_to.default_content()
                        driver.switch_to.frame(i)
                        point_input = WebDriverWait(driver, 5).until(
                            EC.presence_of_element_located((By.XPATH, point_xpath))
                        )
                        break
                    except TimeoutException:
                        continue

                if point_input is None:
                    raise TimeoutException("找不到分配額度輸入框")

                driver.execute_script("arguments[0].value = '';", point_input)
                point_input.clear()
                point_input.send_keys(str(abs(int(adjustment))))
                print(Fore.GREEN + f"已輸入調整金額: {abs(int(adjustment))}" + Style.RESET_ALL)
                time.sleep(1)

                # 根據調整方向選擇「存入」或「扣除」
                if adjustment >= 0:
                    # 存入：value="1"
                    operation_xpath = "//input[@type='radio' and contains(@name,'operation') and @value='1']"
                    op_label = "存入"
                else:
                    # 扣除：value="2"
                    operation_xpath = "//input[@type='radio' and contains(@name,'operation') and @value='2']"
                    op_label = "扣除"

                operation_radio = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, operation_xpath))
                )
                driver.execute_script("arguments[0].click();", operation_radio)
                print(Fore.GREEN + f"已選擇操作方式: {op_label}" + Style.RESET_ALL)
                time.sleep(0.5)

                # 點擊保存按鈕（在同一 iframe 內）
                save_button = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, "//button[@name='__submit' and @value='save']"))
                )
                driver.execute_script("arguments[0].click();", save_button)
                print(Fore.GREEN + f"已點擊保存，目標餘額: {actual_target:,.0f}" + Style.RESET_ALL)
                time.sleep(2)
                
                # ==================================================
                # 存檔後，遍歷 iframe 找 X 返回列表
                # ==================================================
                close_xpath = "//button[contains(text(),'關閉當前頁面')]"
                close_btn = None
                driver.switch_to.default_content()
                num_iframes = len(driver.find_elements(By.TAG_NAME, "iframe"))
                for i in range(num_iframes):
                    try:
                        driver.switch_to.default_content()
                        driver.switch_to.frame(i)
                        close_btn = WebDriverWait(driver, 5).until(
                            EC.presence_of_element_located((By.XPATH, close_xpath))
                        )
                        break
                    except TimeoutException:
                        continue

                if close_btn:
                    driver.execute_script("arguments[0].click();", close_btn)
                    print(Fore.GREEN + "已點擊 X 返回列表" + Style.RESET_ALL)
                    time.sleep(2)

                driver.switch_to.default_content()
                print(Fore.GREEN + f"✓ 第 {member_number} 個會員處理完成" + Style.RESET_ALL)
            except Exception:
                all_success = False
            
            #失敗的話或跳錯誤訊息
            # except Exception as e:
            #     print(Fore.RED + f"處理第 {member_number} 個會員 (ID: {member_id}) 時發生錯誤: {e}" + Style.RESET_ALL)
                # 嘗試遍歷 iframe 找 X 返回列表 TODO
                try:
                    driver.switch_to.default_content()
                    n = len(driver.find_elements(By.TAG_NAME, "iframe"))
                    for i in range(n):
                        try:
                            driver.switch_to.default_content()
                            driver.switch_to.frame(i)
                            cb = driver.find_element(By.XPATH,
                                "//button[contains(text(),'關閉當前頁面')]"
                            )
                            driver.execute_script("arguments[0].click();", cb)
                            time.sleep(2)
                            break
                        except Exception:
                            continue
                except Exception:
                    pass
                driver.switch_to.default_content()
                continue

        print(Fore.GREEN + f"\n所有會員餘額處理完成！" + Style.RESET_ALL)
        return all_success

    except Exception as e:
        driver.switch_to.default_content()
        print(Fore.RED + f"處理會員餘額時發生錯誤: {e}" + Style.RESET_ALL)
        raise

@dataclass
class JzReturnPlatform:
    key: str = "jz"
    browser_profile: str = "jz"
    proxy_profile: str = "jz"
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


def create_platform(platform: str) -> JzReturnPlatform:
    if platform != "jz":
        raise ValueError(f"JZ 回分模組不支援平台：{platform}")
    return JzReturnPlatform()


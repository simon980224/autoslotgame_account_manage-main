from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin

import cv2
import ddddocr
import numpy as np
import requests
from colorama import Fore, Style
from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from create_account.actions import (
    AccountTextWriter,
    CreationResultCollector,
    account_password,
    creation_count,
    desktop_output_path,
)

URL = "https://v9zu133441.cj1831.com/agent/sign/in"
BASE_URL = "https://v9zu133441.cj1831.com"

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
            # print(Fore.CYAN + f"正在獲取驗證碼圖片... (嘗試 {attempt + 1}/{max_retries})" + Style.RESET_ALL)
            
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
                print(Fore.YELLOW + "驗證碼圖片下載失敗，準備刷新..." + Style.RESET_ALL)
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
                print(Fore.YELLOW + "驗證碼圖片解析失敗，準備刷新..." + Style.RESET_ALL)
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
                print(Fore.GREEN + f"驗證碼識別結果: {captcha_text}" + Style.RESET_ALL)
                return captcha_text
            else:
                if captcha_text:
                    print(Fore.YELLOW + f"驗證碼格式不正確（需要5位數字，實際: {len(captcha_text)}位）: {captcha_text}" + Style.RESET_ALL)
                else:
                    print(Fore.YELLOW + "未能識別出驗證碼" + Style.RESET_ALL)
                
                # 如果還有重試機會，點擊驗證碼圖片刷新
                if attempt < max_retries - 1:
                    print(Fore.CYAN + "點擊驗證碼圖片刷新..." + Style.RESET_ALL)
                    captcha_img.click()
                    time.sleep(1)
                    continue
                
                return None
                
        except Exception as e:
            print(Fore.RED + f"驗證碼識別發生錯誤: {e}" + Style.RESET_ALL)
            if attempt < max_retries - 1:
                print(Fore.CYAN + "準備重試..." + Style.RESET_ALL)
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

def login(driver, account, password, retry_count=0, max_retries=3):
    """使用提供的帳號密碼自動登入"""

    if retry_count > 0:
        print(Fore.YELLOW + f"正在重試登入... (第 {retry_count}/{max_retries} 次)" + Style.RESET_ALL)
    else:
        print(f"登入中...")

    # === 定位 XPath ===
    account_xpath = "//input[@id='account']"
    password_xpath = "//input[@id='password']"
    captcha_xpath = "//input[@id='captchaCode']"
    login_button_xpath = "//button[@type='submit' and contains(@class, 'agent-submit-btn')]"
    error_message_xpath = "//div[contains(@class, 'error-message') and contains(., '驗證碼不正確')]"

    try:
        # === 輸入帳號 ===
        acc_el = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, account_xpath))
        )
        acc_el.clear()
        acc_el.send_keys(account)
        # print("已輸入帳號")

        # === 輸入密碼 ===
        pwd_el = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, password_xpath))
        )
        pwd_el.clear()
        pwd_el.send_keys(password)
        # print("已輸入密碼")

        # === 輸入驗證碼 ===
        captcha_el = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, captcha_xpath))
        )
        captcha_el.click()
        time.sleep(0.5)
        
        # 自動識別驗證碼（最多嘗試3次刷新）
        captcha_text = recognize_captcha(driver, max_retries=3)
        if captcha_text:
            captcha_el.clear()
            captcha_el.send_keys(captcha_text)
            print(Fore.GREEN + f"已自動輸入驗證碼: {captcha_text}" + Style.RESET_ALL)
            time.sleep(1)
        else:
            print(Fore.YELLOW + "自動識別失敗，請手動輸入驗證碼..." + Style.RESET_ALL)
            input(Fore.YELLOW + "請在瀏覽器中手動輸入驗證碼，完成後按 Enter 繼續..." + Style.RESET_ALL)

        print("帳密輸入完成")

        # === 點擊登入按鈕 ===
        login_btn = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, login_button_xpath))
        )
        login_btn.click()

        # 檢查是否出現驗證碼錯誤（等待最多3秒讓錯誤訊息出現）
        try:
            WebDriverWait(driver, 3).until(
                EC.visibility_of_element_located((By.XPATH, error_message_xpath))
            )
            print(Fore.RED + "⚠️ 驗證碼不正確，準備重新嘗試..." + Style.RESET_ALL)

            # 點擊驗證碼圖片強制刷新，確保下次辨識的是新圖片
            try:
                captcha_img = driver.find_element(By.XPATH, '//img[@alt="captchaCode"]')
                captcha_img.click()
                time.sleep(1)
            except Exception:
                pass

            # 如果還有重試機會，重新執行登入
            if retry_count < max_retries:
                time.sleep(1)
                return login(driver, account, password, retry_count + 1, max_retries)
            else:
                print(Fore.RED + f"已達到最大重試次數 ({max_retries})，放棄登入" + Style.RESET_ALL)
                return account, password
        except TimeoutException:
            # 超時沒有出現錯誤訊息，代表登入成功
            pass

        # 等待跳轉完成
        time.sleep(6)

        # 透過原生點擊逐一關閉公告，讓網站正常收到關閉事件
        closed_count = close_announcement_popup(driver)
        if not closed_count:
            print("未發現公告彈窗或已關閉")

    except Exception as e:
        print(" 登入時發生錯誤:", e)

    # 回傳登入帳密（寫 txt 用）
    return account, password

def agent_control(driver):
    """登入完成後，依照順序點擊 會員管理 → 創建直屬會員"""

    try:
        time.sleep(3)

        # ============================
        # 1️⃣ 先回到主頁面
        # ============================
        driver.switch_to.default_content()

        # ============================
        # 2️⃣ 點擊「會員管理」
        # ============================
        # print("尋找會員管理按鈕...")

        member_button_xpath = "//a[@data-index='my-user']//span[normalize-space()='會員管理']"

        member_btn = WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.XPATH, member_button_xpath))
        )

        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});",
            member_btn
        )
        time.sleep(1)

        member_btn = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, member_button_xpath))
        )

        member_btn.click()
        # print("✓ 已點擊會員管理")

        # ============================
        # 3️⃣ 等待會員管理分頁啟用
        # ============================
        # print("等待會員管理標籤頁載入...")

        driver.switch_to.default_content()

        tab_xpath = (
            "//a[contains(@class, 'active') "
            "and contains(@class, 'J_menuTab') "
            "and @data-id='/agent/user/my-user-search']"
        )

        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.XPATH, tab_xpath))
        )

        time.sleep(3)

        # ============================
        # 4️⃣ 直接在 iframe 中尋找「創建直屬會員」按鈕
        # ============================
        # print("尋找創建直屬會員按鈕...")

        create_direct_user_xpath = (
            "//a[contains(@class, 'J_menuItem') "
            "and @title='創建直屬會員' "
            "and contains(@href, '/agent/user/my-user-create')]"
        )

        create_btn = None

        # 回到主頁並搜尋所有 iframe
        driver.switch_to.default_content()
        iframes = driver.find_elements(By.TAG_NAME, "iframe")

        # print(f"搜尋 {len(iframes)} 個 iframe...")

        for index, iframe in enumerate(iframes, 1):
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(iframe)

                create_btn = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, create_direct_user_xpath))
                )

                # print(f"✓ 在第 {index} 個 iframe 找到創建直屬會員按鈕")
                break

            except TimeoutException:
                continue

        if create_btn is None:
            raise TimeoutException("在所有 iframe 中都找不到創建直屬會員按鈕")

        # ============================
        # 5️⃣ 滾動到按鈕位置並點擊
        # ============================
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
            create_btn
        )
        time.sleep(1)

        # 點擊「創建直屬會員」
        try:
            webdriver.ActionChains(driver).move_to_element(create_btn).pause(0.3).click().perform()
            # print("✓ 已點擊創建直屬會員按鈕")
        except Exception as e:
            print(f"⚠ ActionChains 點擊失敗，改用 JS click")
            driver.execute_script("arguments[0].click();", create_btn)
            # print("✓ 已使用 JS 點擊創建直屬會員")

        time.sleep(3)

        # ============================
        # 6️⃣ 回到主頁，檢查是否進入創建頁面
        # ============================
        driver.switch_to.default_content()

        try:
            WebDriverWait(driver, 20).until(
                lambda d: (
                    len(d.find_elements(
                        By.XPATH,
                        "//a[contains(@class, 'active') and contains(@data-id, '/agent/user/my-user-create')]"
                    )) > 0
                    or
                    any(
                        "/agent/user/my-user-create" in (iframe.get_attribute("src") or "")
                        for iframe in d.find_elements(By.TAG_NAME, "iframe")
                    )
                )
            )

            # print("✓ 已進入創建直屬會員頁面")

        except TimeoutException:
            print("⚠ 已點擊，但沒有偵測到創建直屬會員頁面")
            print("可能原因：有彈窗、權限限制、或頁面載入較慢")

    except Exception as e:
        print("agent_control 發生錯誤：", e)
        print("提示：請確認是否已成功登入，並且會員管理頁面有正常載入")

def create_account(driver):
    """
    創建會員帳號流程（新版本：所有欄位在同一頁）
    順序：帳號 → 暱稱 → 密碼 → 分配額度 → 限紅組 → 保存
    """

    wait = WebDriverWait(driver, 15)

    # === XPath 定義 ===
    random_btn_xpath = (
        "//button[contains(normalize-space(.), '自動生成')]"
        " | //a[contains(normalize-space(.), '自動生成')]"
        " | //input[contains(@value, '自動生成')]"
        " | //button[contains(normalize-space(.), '隨機')]"
        " | //a[contains(normalize-space(.), '隨機')]"
    )

    account_input_xpath = (
        "//input[@type='text' and contains(@placeholder, '請輸入帳號')] "
        "| //input[@type='text' and contains(@name, '[username]') and not(contains(@name, 'parent')) and not(@readonly)] "
        "| //input[@type='text' and contains(@name, '[username]') and not(@readonly)]"
    )

    nickname_xpath = (
        "//input[contains(@id, '-nickname') "
        "or contains(@name, '[nickname]') "
        "or contains(@name, 'nickname')]"
    )

    password_input_xpath = (
        "//input[contains(@id, '-password') "
        "or contains(@name, '[password]') "
        "or contains(@name, 'password')]"
    )

    credit_input_xpath = (
        "//input[contains(@id, '-point') "
        "or contains(@name, '[point]') "
        "or contains(@name, 'point')]"
    )

    limit_group_xpath = (
        "//select[contains(@id, '-limit_group_id') "
        "or contains(@name, '[limit_group_id') "
        "or contains(@name, 'limit_group_id')]"
    )

    save_btn_xpath = (
        "//button[@type='submit' and @value='save']"
        " | //button[contains(normalize-space(.), '保存')]"
        " | //input[@type='submit' and contains(@value, '保存')]"
    )

    # === 固定值 ===
    default_password = "aaaa1111@"
    credit_amount = "5000"

    def safe_click(element, name):
        """安全點擊元素"""
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
            element
        )
        time.sleep(0.5)

        try:
            webdriver.ActionChains(driver).move_to_element(element).pause(0.2).click().perform()
            # print(f"✓ 已點擊{name}")
        except Exception as e:
            print(f"⚠ ActionChains 點擊{name}失敗，改用 JS click：{e}")
            driver.execute_script("arguments[0].click();", element)
            print(f"✓ 已使用 JS 點擊{name}")

    def switch_to_create_iframe():
        """
        切換到創建會員頁面的 iframe
        不使用舊 iframe 物件，避免 no such element / stale element
        """

        driver.switch_to.default_content()
        time.sleep(1)

        # 先印出目前所有 iframe，方便確認
        iframes = driver.find_elements(By.TAG_NAME, "iframe")
        # print(f"目前找到 {len(iframes)} 個 iframe")

        target_index = None

        # 第一輪：用 src / data-id 找 /agent/user/my-user-create
        for index in range(len(iframes)):
            driver.switch_to.default_content()

            # 每次都重新抓 iframe，避免 iframe 物件失效
            fresh_iframes = driver.find_elements(By.TAG_NAME, "iframe")

            if index >= len(fresh_iframes):
                continue

            iframe = fresh_iframes[index]

            try:
                iframe_info = driver.execute_script("""
                    return {
                        src: arguments[0].getAttribute('src') || '',
                        dataId: arguments[0].getAttribute('data-id') || '',
                        name: arguments[0].getAttribute('name') || '',
                        id: arguments[0].getAttribute('id') || '',
                        style: arguments[0].getAttribute('style') || ''
                    };
                """, iframe)

                iframe_text = (
                    iframe_info.get("src", "") + " " +
                    iframe_info.get("dataId", "") + " " +
                    iframe_info.get("name", "") + " " +
                    iframe_info.get("id", "") + " " +
                    iframe_info.get("style", "")
                )

                # print("-" * 50)
                # print(f"iframe 第 {index + 1} 個")
                # print(f"src     = {iframe_info.get('src')}")
                # print(f"data-id = {iframe_info.get('dataId')}")
                # print(f"name    = {iframe_info.get('name')}")
                # print(f"id      = {iframe_info.get('id')}")
                # print(f"style   = {iframe_info.get('style')}")

                if "/agent/user/my-user-create" in iframe_text:
                    target_index = index
                    # print(f"✓ 找到創建會員 iframe：第 {index + 1} 個")
                    break

            except Exception as e:
                print(f"⚠ 讀取 iframe 第 {index + 1} 個資訊失敗：{e}")

        # 第二輪：如果用 src 找不到，就逐個切進去找表單欄位
        if target_index is None:
            print("⚠ 沒有從 src/data-id 找到創建頁，開始逐個 iframe 檢查表單欄位...")

            for index in range(len(iframes)):
                driver.switch_to.default_content()

                fresh_iframes = driver.find_elements(By.TAG_NAME, "iframe")

                if index >= len(fresh_iframes):
                    continue

                iframe = fresh_iframes[index]

                try:
                    driver.switch_to.frame(iframe)
                    time.sleep(0.5)

                    has_account_input = len(driver.find_elements(By.XPATH, account_input_xpath)) > 0
                    has_password_input = len(driver.find_elements(By.XPATH, password_input_xpath)) > 0
                    has_nickname_input = len(driver.find_elements(By.XPATH, nickname_xpath)) > 0

                    # print(
                    #     f"iframe 第 {index + 1} 個檢查結果："
                    #     f"帳號欄位={has_account_input}, "
                    #     f"密碼欄位={has_password_input}, "
                    #     f"暱稱欄位={has_nickname_input}"
                    # )

                    if has_account_input or has_password_input or has_nickname_input:
                        # print(f"✓ 已切換到創建表單 iframe：第 {index + 1} 個")
                        return True

                except Exception as e:
                    print(f"⚠ 切換 iframe 第 {index + 1} 個失敗：{e}")
                    continue

        # 如果第一輪有找到 target_index，切換進去
        if target_index is not None:
            driver.switch_to.default_content()

            fresh_iframes = driver.find_elements(By.TAG_NAME, "iframe")

            if target_index >= len(fresh_iframes):
                raise Exception("創建會員 iframe 已失效，請重新點擊創建直屬會員")

            driver.switch_to.frame(fresh_iframes[target_index])
            time.sleep(1)

            # print(f"✓ 已切換到創建會員 iframe：第 {target_index + 1} 個")
            return True

        raise Exception("找不到創建會員表單 iframe")

    try:
        # === 0️⃣ 切換到創建會員 iframe ===
        switch_to_create_iframe()
        time.sleep(1)  # 等待 iframe 完全載入

        # === 1️⃣ 讀取帳號欄位 ===
        account_value = None
        # print("正在讀取帳號...")

        try:
            account_input = wait.until(
                EC.presence_of_element_located((By.XPATH, account_input_xpath))
            )
            time.sleep(1)  # 等待元素穩定

            account_value = account_input.get_attribute("value")

            if account_value and account_value.strip():
                account_value = account_value.strip()
                print(f"頁面已有預先生成的帳號：{account_value}")
                time.sleep(1)  # 確認讀取完成
            else:
                account_value = None

        except Exception:
            account_value = None

        # === 2️⃣ 如果沒有帳號，點擊自動生成 ===
        if not account_value:
            print("未找到預先生成的帳號，點擊自動生成按鈕...")

            random_btn = wait.until(
                EC.presence_of_element_located((By.XPATH, random_btn_xpath))
            )

            safe_click(random_btn, "自動生成按鈕")

            time.sleep(3)  # 等待生成完成

            # 再次讀取生成的帳號
            for attempt in range(10):
                try:
                    account_input = driver.find_element(By.XPATH, account_input_xpath)
                    account_value = account_input.get_attribute("value")

                    if account_value and account_value.strip():
                        account_value = account_value.strip()
                        print(f"✓ 成功讀取自動生成的帳號：{account_value}")
                        time.sleep(1)  # 確認讀取完成
                        break

                    print(f"第 {attempt + 1} 次尚未讀取到帳號，繼續等待...")
                    time.sleep(1)

                except Exception:
                    time.sleep(1)

        if not account_value:
            raise Exception("無法讀取帳號")

        time.sleep(1)  # 確保帳號已穩定

        # === 3️⃣ 填入暱稱 ===
        nickname = generate_random_name()

        nickname_input = wait.until(
            EC.presence_of_element_located((By.XPATH, nickname_xpath))
        )

        nickname_input.clear()
        nickname_input.send_keys(nickname)

        # print(f"✓ 已輸入暱稱：{nickname}")
        time.sleep(1)  # 等待輸入完成

        # === 4️⃣ 填入密碼 ===
        password_input = wait.until(
            EC.presence_of_element_located((By.XPATH, password_input_xpath))
        )

        password_input.clear()
        password_input.send_keys(default_password)

        # print("✓ 已輸入密碼")
        time.sleep(1)  # 等待輸入完成

        # === 5️⃣ 填入分配額度 ===
        credit_input = wait.until(
            EC.presence_of_element_located((By.XPATH, credit_input_xpath))
        )

        credit_input.clear()
        credit_input.send_keys(credit_amount)

        # print(f"✓ 已輸入額度：{credit_amount}")
        time.sleep(1)  # 等待輸入完成

        # === 6️⃣ 選擇限紅組 ===
        limit_select = wait.until(
            EC.presence_of_element_located((By.XPATH, limit_group_xpath))
        )

        select = Select(limit_select)

        selected = False

        for option in select.options:
            option_value = option.get_attribute("value")
            option_text = option.text.strip()

            if option_value:
                select.select_by_value(option_value)
                # print(f"✓ 已選擇限紅組：{option_text}")
                selected = True
                break

        if not selected:
            print("⚠ 沒有可選擇的限紅組")

        time.sleep(1)  # 等待選擇完成
        # === 7️⃣ 點擊保存 ===
        save_btn = wait.until(
            EC.presence_of_element_located((By.XPATH, save_btn_xpath))
        )

        safe_click(save_btn, "保存按鈕")

        time.sleep(3)  # 等待保存完成

        # === 8️⃣ 點擊創建會員頁籤的 X 關閉按鈕 ===
        try:
            # print("準備關閉創建會員頁籤...")

            # 重要：X 關閉按鈕通常在主頁 tab 上，不在 iframe 裡
            driver.switch_to.default_content()
            time.sleep(1)

            close_tab_xpath = (
                "//a[contains(@class, 'J_menuTab') "
                "and contains(@class, 'active') "
                "and contains(@data-id, '/agent/user/my-user-create')]"
                "//i[contains(@class, 'fa-times-circle')]"
            )

            close_btn = wait.until(
                EC.presence_of_element_located((By.XPATH, close_tab_xpath))
            )

            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
                close_btn
            )
            time.sleep(0.5)

            try:
                close_btn.click()
                # print("✓ 已點擊創建會員頁籤 X")
            except Exception as e:
                print(f"⚠ 一般 click 失敗，改用 JS click：{e}")
                driver.execute_script("arguments[0].click();", close_btn)
                print("✓ 已使用 JS 點擊創建會員頁籤 X")

            time.sleep(1)

        except Exception as e:
            print(f"⚠ 點擊創建會員頁籤 X 失敗：{e}")

        # print(f"✓ 會員創建完成：{account_value}")

        return {
            "account": account_value,
            "password": default_password
        }

    except Exception as e:
        print(f"⚠ create_account 發生錯誤：{e}")

        return {
            "account": "ERROR",
            "password": default_password
        }

@dataclass
class JzCreatePlatform:
    key: str = "jz"
    browser_profile: str = "jz"
    proxy_profile: str = "jz"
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
                writer.append(created_account)
                self.collector.success(agent_account, created_account)
                print(Fore.GREEN + f"{prefix} 已寫入：{created_account} -> {writer.path}" + Style.RESET_ALL)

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


def create_platform(platform: str) -> JzCreatePlatform:
    if platform != "jz":
        raise ValueError(f"JZ 模組不支援平台：{platform}")
    return JzCreatePlatform()


from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin

import cv2
import ddddocr
import numpy as np
import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from selenium.common import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from get_report.actions import ReportCollector, account_password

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


def input_account_password(driver, account, password, retry_count=0, max_retries=3):
    """
    輸入指定帳密和驗證碼（支持驗證碼錯誤重試）
    """
    if retry_count > 0:
        print(f"正在重試登入... (第 {retry_count}/{max_retries} 次)")

    wait = WebDriverWait(driver, 10)
    error_message_xpath = "//div[contains(@class, 'error-message') and contains(., '驗證碼不正確')]"

    # 輸入帳號
    acc_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, "//input[@id='account']")
    ))
    acc_input.clear()
    acc_input.send_keys(account)

    # 輸入密碼
    pwd_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, "//input[@id='password']")
    ))
    pwd_input.clear()
    pwd_input.send_keys(password)
    time.sleep(0.5)

    # 輸入驗證碼
    captcha_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, "//input[@id='captchaCode']")
    ))
    captcha_input.click()
    time.sleep(0.5)

    # 自動識別驗證碼（最多嘗試3次刷新）
    captcha_text = recognize_captcha(driver, max_retries=3)
    if captcha_text:
        captcha_input.clear()
        captcha_input.send_keys(captcha_text)
        print(f"已自動輸入驗證碼: {captcha_text}")
        time.sleep(1)
    else:
        print("自動識別失敗，請手動輸入驗證碼...")
        input("請在瀏覽器中手動輸入驗證碼，完成後按 Enter 繼續...")

    # 點擊登入按鈕
    login_btn = wait.until(EC.element_to_be_clickable((
        By.XPATH,
        "//button[@type='submit' and contains(@class, 'agent-submit-btn')]"
    )))
    login_btn.click()

    # 檢查是否出現驗證碼錯誤（等待最多3秒讓錯誤訊息出現）
    try:
        WebDriverWait(driver, 3).until(
            EC.visibility_of_element_located((By.XPATH, error_message_xpath))
        )
        print("⚠️ 驗證碼不正確，準備重新嘗試...")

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
            return input_account_password(driver, account, password, retry_count + 1, max_retries)
        else:
            print(f"已達到最大重試次數 ({max_retries})，放棄登入")
    except TimeoutException:
        # 超時沒有出現錯誤訊息，代表登入成功
        pass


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


def navigate_to_account_report(driver):
    """
    導航到輸贏報表頁面
    """
    try:
        print("正在點擊「輸贏報表」...")
        wait = WebDriverWait(driver, 20)

        # 點擊「輸贏報表」選單連結
        account_report = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//a[@data-index='user-vip-comm-report-search']//span[contains(@class,'nav-label') and text()='輸贏報表']"))
        )
        account_report.click()
        time.sleep(2)

        # # 切換頁面後再次關閉可能出現的公告彈窗
        # close_announcement_popup(driver)

    except Exception as e:
        print(f"導航到輸贏報表失敗: {e}")
        raise


def wait_report_idle(driver, timeout=60):
    """
    等待報表查詢完成。

    JZ 這邊只判斷兩件事：
    1. #report-tbody 出現資料列
    2. 畫面出現「暫無數據」
    """
    start_time = time.time()
    last_state = None
    stable_times = 0

    while time.time() - start_time < timeout:
        try:
            row_count = driver.execute_script("""
                return document.querySelectorAll('#report-tbody > tr').length;
            """)

            has_no_data = driver.execute_script("""
                const text = document.body ? document.body.innerText : '';
                return text.includes('暫無數據');
            """)

            current_state = f"rows:{row_count}|no_data:{has_no_data}"

            if row_count > 0 or has_no_data:
                if current_state == last_state:
                    stable_times += 1
                else:
                    stable_times = 0
                    last_state = current_state

                if stable_times >= 2:
                    return True

        except Exception:
            pass

        time.sleep(1)

    return True


def get_report_scroll_container(driver):
    """
    找到報表的可捲動容器。
    找不到就回傳 None，後面改用 window 捲動。
    """
    try:
        return driver.execute_script("""
            const tbody = document.querySelector('#report-tbody');
            if (!tbody) return null;

            let el = tbody.parentElement;

            while (el && el !== document.body) {
                const style = window.getComputedStyle(el);
                const overflowY = style.overflowY;

                if (
                    (overflowY === 'auto' || overflowY === 'scroll') &&
                    el.scrollHeight > el.clientHeight + 20
                ) {
                    return el;
                }

                el = el.parentElement;
            }

            return null;
        """)
    except:
        return None


def scroll_report_to_top(driver, scroll_container=None):
    """
    捲回報表上方。
    目的：
    1. 避免上次抓資料後停在下面，導致找不到上週 / 本週按鈕
    2. 抓資料前從第一筆開始
    """
    try:
        if scroll_container:
            driver.execute_script("arguments[0].scrollTop = 0;", scroll_container)
        else:
            driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(0.8)
    except:
        pass


def scroll_report_down(driver, scroll_container=None):
    """
    報表往下捲一段，讓懶載入資料跑出來。
    """
    try:
        if scroll_container:
            driver.execute_script("""
                arguments[0].scrollTop = arguments[0].scrollTop + Math.max(arguments[0].clientHeight * 0.8, 300);
            """, scroll_container)
        else:
            driver.execute_script("""
                window.scrollBy(0, Math.max(window.innerHeight * 0.8, 300));
            """)
        time.sleep(0.8)
    except:
        pass


def is_report_scroll_bottom(driver, scroll_container=None):
    """
    判斷報表是否已經捲到底。
    """
    try:
        if scroll_container:
            return driver.execute_script("""
                return arguments[0].scrollTop + arguments[0].clientHeight >= arguments[0].scrollHeight - 10;
            """, scroll_container)

        return driver.execute_script("""
            return window.innerHeight + window.pageYOffset >= document.body.scrollHeight - 10;
        """)
    except:
        return True


def extract_member_data(driver, login_account):
    """
    抓取遊戲會員報表資料。

    這版依照 JZ 報表 tbody#report-tbody 的 DOM 結構抓取：
    - 每一筆資料是 #report-tbody > tr[data-user-id]
    - 帳號在第 1 欄 td 裡 font-weight:bold 的 div
    - 金額欄位優先抓 data-amount，沒有 data-amount 才抓文字
    - 會往下捲，避免表格懶載入時只抓到目前畫面
    """
    try:
        print("正在抓取報表資料...")

        wait_report_idle(driver, timeout=60)

        scroll_container = get_report_scroll_container(driver)
        scroll_report_to_top(driver, scroll_container)

        processed_accounts = set()
        data_list = []

        last_data_count = -1
        same_count_times = 0

        # 最多往下捲 40 次，避免無限迴圈
        for scroll_round in range(40):
            wait_report_idle(driver, timeout=30)

            rows_data = driver.execute_script("""
                const rows = Array.from(document.querySelectorAll('#report-tbody > tr[data-user-id]'));

                function getText(el) {
                    return el ? (el.textContent || el.innerText || '').trim() : '';
                }

                function getTdValue(tds, index) {
                    const td = tds[index];
                    if (!td) return '';

                    // 優先抓 data-amount，因為負數、金額通常放這裡最準
                    const amount = td.getAttribute('data-amount');
                    if (amount !== null && amount !== undefined) {
                        return amount.trim();
                    }

                    return td.innerText.trim();
                }

                return rows.map(row => {
                    const tds = Array.from(row.querySelectorAll(':scope > td'));

                    const userId = row.getAttribute('data-user-id') || '';
                    const level = row.getAttribute('data-level') || '0';
                    const isAgent = row.getAttribute('data-is-agent') || '0';

                    // 第一格裡面有帳號名稱，例如 jm3942 / ht6961
                    const nameEl = tds[0]?.querySelector('div[style*="font-weight: bold"][style*="white-space: nowrap"]');
                    const name = getText(nameEl);

                    return {
                        user_id: userId,
                        name: name,
                        level: level,
                        is_agent: isAgent,

                        // td index 對照：
                        // 0  = 會員資訊
                        // 1  = 注單筆數
                        // 2  = 下注金額
                        // 3  = 有效投注
                        // 4  = 會員輸贏
                        // 5  = 會員退水
                        // 6  = 個人佔成
                        // 8  = 應收下線
                        // 9  = 個人退水
                        // 16 = 個人盈虧

                        order_count: getTdValue(tds, 1),
                        bet_amount: getTdValue(tds, 2),
                        valid_bet: getTdValue(tds, 3),
                        member_result: getTdValue(tds, 4),
                        member_rebate: getTdValue(tds, 5),
                        personal_share: getTdValue(tds, 6),
                        receivable: getTdValue(tds, 8),
                        personal_rebate: getTdValue(tds, 9),
                        personal_profit: getTdValue(tds, 16)
                    };
                });
            """)

            # print(f"第 {scroll_round + 1} 輪，目前 DOM 找到 {len(rows_data)} 筆會員資料行")

            for row in rows_data:
                try:
                    user_id = str(row.get("user_id", "")).strip()
                    name = str(row.get("name", "")).strip()

                    if not name:
                        continue

                    if name in processed_accounts:
                        continue

                    # 如果是登入帳號，忽略
                    if login_account in name or login_account == user_id:
                        continue

                    processed_accounts.add(name)

                    member_data = {
                        "姓名帳號": name,
                        "代理層級": row.get("level", "0"),
                        "注單筆數": row.get("order_count", ""),
                        "下注金額": row.get("bet_amount", ""),
                        "有效投注": row.get("valid_bet", ""),
                        "會員輸贏": row.get("member_result", ""),
                        "會員退水": row.get("member_rebate", ""),
                        "個人佔成": row.get("personal_share", ""),
                        "個人退水": row.get("personal_rebate", ""),
                        "應收下線": row.get("receivable", ""),
                        "個人盈虧": row.get("personal_profit", "")
                    }

                    data_list.append(member_data)

                except Exception as e:
                    print(f"整理某筆資料時發生錯誤: {e}")
                    continue

            if len(data_list) == last_data_count:
                same_count_times += 1
            else:
                same_count_times = 0
                last_data_count = len(data_list)

            bottom = is_report_scroll_bottom(driver, scroll_container)

            # 已到底，而且連續兩輪沒有新資料，就停止
            if bottom and same_count_times >= 2:
                break

            scroll_report_down(driver, scroll_container)

        # print(f"成功抓取 {len(data_list)} 筆有效資料")
        return data_list

    except Exception as e:
        print(f"抓取報表資料失敗: {e}")
        import traceback
        traceback.print_exc()
        return []


def export_to_excel(all_accounts_data):
    """
    將所有帳號的報表資料匯出為一個 Excel 檔案到桌面（上週和本週放在同一個工作表）
    """
    try:
        # 獲取桌面路徑
        desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")

        # 根據 URL 決定檔案名稱
        if URL == "https://admin.fin88.app":
            file_name = "FIN報表.xlsx"
        elif URL == "https://admin.tg5688.com":
            file_name = "TG報表.xlsx"
        elif URL == "https://admin.richpanda.vip":
            file_name = "富胖達報表.xlsx"
        elif URL == "https://3961kg0.jjl-game.com/agent/sign/in":
            file_name = "JZ報表.xlsx"
        else:
            file_name = "報表.xlsx"

        file_path = os.path.join(desktop_path, file_name)

        print(f"\n正在匯出 Excel 檔案到: {file_path}")

        # 創建新的工作簿
        wb = Workbook()
        ws = wb.active
        ws.title = "遊戲會員報表"

        # 標題樣式
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        header_alignment = Alignment(horizontal="center", vertical="center")

        # 寫入標題(加上週期欄位和帳號欄位)
        headers = ["週期", "登入帳號", "姓名帳號", "代理層級", "注單筆數", "下注金額", "有效投注", "會員輸贏", "會員退水", "個人佔成", "個人退水", "應收下線", "個人盈虧"]
        ws.append(headers)

        # 設定標題樣式
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment

        # 寫入上週資料（所有帳號）
        last_week_total = 0
        for account_data in all_accounts_data:
            login_account = account_data["login_account"]
            if account_data["report_data"].get("上週"):
                for data in account_data["report_data"]["上週"]:
                    ws.append([
                        "上週",
                        login_account,
                        data["姓名帳號"],
                        data["代理層級"],
                        data["注單筆數"],
                        data["下注金額"],
                        data["有效投注"],
                        data["會員輸贏"],
                        data["會員退水"],
                        data["個人佔成"],
                        data["個人退水"],
                        data["應收下線"],
                        data["個人盈虧"]
                    ])
                    # 累加應收下線（處理逗號和正負號）
                    try:
                        receivable_value = float(data["應收下線"].replace(",", ""))
                        last_week_total += receivable_value
                    except:
                        pass

        # 加入上週總計行
        ws.append([
            "上週",
            "總應收下線",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            f"{last_week_total:,.2f}",
            ""
        ])

        # 空一行
        ws.append(["", "", "", "", "", "", "", "", "", "", "", "", ""])

        # 寫入本週資料（所有帳號）
        this_week_total = 0
        for account_data in all_accounts_data:
            login_account = account_data["login_account"]
            if account_data["report_data"].get("本週"):
                for data in account_data["report_data"]["本週"]:
                    ws.append([
                        "本週",
                        login_account,
                        data["姓名帳號"],
                        data["代理層級"],
                        data["注單筆數"],
                        data["下注金額"],
                        data["有效投注"],
                        data["會員輸贏"],
                        data["會員退水"],
                        data["個人佔成"],
                        data["個人退水"],
                        data["應收下線"],
                        data["個人盈虧"]
                    ])
                    # 累加應收下線（處理逗號和正負號）
                    try:
                        receivable_value = float(data["應收下線"].replace(",", ""))
                        this_week_total += receivable_value
                    except:
                        pass

        # 加入本週總計行
        ws.append([
            "本週",
            "總應收下線",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            f"{this_week_total:,.2f}",
            ""
        ])

        # 調整列寬
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            ws.column_dimensions[column_letter].width = min(max_length + 2, 50)

        # 儲存檔案
        wb.save(file_path)
        print(f"Excel 檔案已成功匯出: {file_path}")
        return file_path

    except Exception as e:
        print(f"匯出 Excel 失敗: {e}")
        import traceback
        traceback.print_exc()
        return None


def query_game_member_reports(driver, login_account):
    """
    查詢遊戲會員報表：上週 → 抓資料 → 本週 → 抓資料

    固定邏輯：
    1. 找到報表 iframe
    2. 點「上週」
    3. quick-date-btn 會自動查詢，所以不再額外點查詢按鈕
    4. 上週如果顯示「暫無數據」，視為正常，直接跳過上週
    5. 回到同一個報表 iframe
    6. 往下滑找「本週」
    7. 點「本週」
    8. 有資料就抓，暫無數據就回傳空資料
    """

    last_week_button_xpath = "//button[contains(@class,'quick-date-btn') and @data-period='last_week']"
    this_week_button_xpath = "//button[contains(@class,'quick-date-btn') and @data-period='week']"
    no_data_xpath = "//td[contains(normalize-space(), '暫無數據')]"

    report_frame_path = None

    def scroll_top():
        """在目前頁面 / iframe 捲到最上面。"""
        try:
            driver.execute_script("""
                window.scrollTo(0, 0);

                const doc = document.scrollingElement || document.documentElement || document.body;
                if (doc) {
                    doc.scrollTop = 0;
                    doc.dispatchEvent(new Event('scroll', { bubbles: true }));
                }
            """)
        except Exception:
            pass

    def scroll_down():
        """在目前頁面 / iframe 往下滑一段。"""
        try:
            driver.execute_script("""
                window.scrollBy(0, 500);

                const doc = document.scrollingElement || document.documentElement || document.body;
                if (doc) {
                    doc.scrollTop = doc.scrollTop + 500;
                    doc.dispatchEvent(new Event('scroll', { bubbles: true }));
                }
            """)
        except Exception:
            pass

    def switch_to_frame_path(frame_path):
        """
        依照 iframe 路徑切換。
        例如 [1] 代表 default_content -> 第 2 個 iframe。
        """
        driver.switch_to.default_content()

        for idx in frame_path:
            frames = driver.find_elements(By.TAG_NAME, "iframe")

            if idx >= len(frames):
                raise TimeoutException(f"iframe 路徑失效，找不到 iframe index: {idx}")

            driver.switch_to.frame(frames[idx])

    def find_report_frame_path(max_depth=4):
        """
        找到報表 iframe。
        只用「上週」按鈕找一次 iframe。
        找到後，後面查本週都回到同一個 iframe。
        """

        def dfs(path, depth):
            try:
                scroll_top()
                time.sleep(0.3)

                for _ in range(8):
                    buttons = driver.find_elements(By.XPATH, last_week_button_xpath)

                    if buttons:
                        return path

                    scroll_down()
                    time.sleep(0.4)

            except Exception:
                pass

            if depth >= max_depth:
                return None

            try:
                frames = driver.find_elements(By.TAG_NAME, "iframe")
            except Exception:
                return None

            for idx in range(len(frames)):
                try:
                    driver.switch_to.frame(frames[idx])

                    result = dfs(path + [idx], depth + 1)

                    if result is not None:
                        return result

                except Exception:
                    pass

                finally:
                    try:
                        driver.switch_to.parent_frame()
                    except Exception:
                        pass

            return None

        driver.switch_to.default_content()
        return dfs([], 0)

    def switch_to_report_frame():
        """
        切到報表 iframe。
        第一次會搜尋，之後直接使用記住的 iframe 路徑。
        """
        nonlocal report_frame_path

        if report_frame_path is None:
            # print("正在尋找報表 iframe...")

            frame_path = find_report_frame_path(max_depth=4)

            if frame_path is None:
                driver.switch_to.default_content()
                raise TimeoutException("找不到報表 iframe")

            report_frame_path = frame_path
            # print(f"已記住報表 iframe 路徑: {report_frame_path}")

        try:
            switch_to_frame_path(report_frame_path)
        except Exception:
            # iframe 如果被頁面重整，重新找一次
            report_frame_path = None
            frame_path = find_report_frame_path(max_depth=4)

            if frame_path is None:
                driver.switch_to.default_content()
                raise TimeoutException("報表 iframe 已重整，重新尋找仍失敗")

            report_frame_path = frame_path
            print(f"重新記住報表 iframe 路徑: {report_frame_path}")
            switch_to_frame_path(report_frame_path)

    def find_button(button_xpath, button_name, timeout=40):
        """
        在目前 iframe 裡找按鈕。
        找不到就往下滑。
        """
        end_time = time.time() + timeout

        while time.time() < end_time:
            try:
                buttons = driver.find_elements(By.XPATH, button_xpath)

                for button in buttons:
                    try:
                        driver.execute_script(
                            "arguments[0].scrollIntoView({block: 'center'});",
                            button
                        )
                        time.sleep(0.3)

                        if button.is_displayed() and button.is_enabled():
                            # print(f"已找到「{button_name}」按鈕")
                            return button

                    except Exception:
                        continue

            except Exception:
                pass

            print(f"找不到「{button_name}」按鈕，往下滑繼續找...")
            scroll_down()
            time.sleep(0.5)

        raise TimeoutException(f"找不到「{button_name}」按鈕")

    def has_no_data():
        """判斷目前是否顯示「暫無數據」。"""
        try:
            elements = driver.find_elements(By.XPATH, no_data_xpath)

            for el in elements:
                try:
                    if el.is_displayed():
                        return True
                except Exception:
                    continue

            return False

        except Exception:
            return False

    def has_report_rows():
        """判斷目前是否有會員資料列。"""
        try:
            rows = driver.find_elements(By.CSS_SELECTOR, "#report-tbody > tr[data-user-id]")
            return len(rows) > 0
        except Exception:
            return False

    def wait_period_result(period_name, timeout=60):
        """
        等待目前週期查詢結果。

        回傳：
        NO_DATA：暫無數據
        HAS_DATA：有資料，或等待逾時但仍嘗試抓資料
        """
        print(f"等待「{period_name}」查詢完成...")

        # 避免剛點本週時，立刻讀到上週殘留的「暫無數據」
        time.sleep(3)

        end_time = time.time() + timeout

        while time.time() < end_time:
            try:
                try:
                    wait_report_idle(driver, timeout=5)
                except Exception:
                    pass

                if has_report_rows():
                    # print(f"「{period_name}」偵測到資料列")
                    return "HAS_DATA"

                if has_no_data():
                    # print(f"「{period_name}」顯示暫無數據，視為正常無資料")
                    return "NO_DATA"

            except Exception:
                pass

            time.sleep(1)

        print(f"「{period_name}」等待逾時，仍嘗試抓資料")
        return "HAS_DATA"

    def click_period(period_name, button_xpath, reset_top=False):
        """
        點擊上週 / 本週。
        quick-date-btn 點擊後會自動查詢，所以這裡不再額外點查詢按鈕。
        """
        switch_to_report_frame()

        if reset_top:
            scroll_top()
            time.sleep(0.5)


        button = find_button(
            button_xpath=button_xpath,
            button_name=period_name,
            timeout=40
        )

        # print(f"正在點擊「{period_name}」按鈕...")

        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});",
            button
        )
        time.sleep(0.5)

        driver.execute_script("arguments[0].click();", button)

        print(f"已點擊「{period_name}」")
        # print("quick-date-btn 會自動查詢，所以不再額外點查詢按鈕")

        return wait_period_result(period_name, timeout=60)

    try:
        # ===== 查詢上週 =====
        last_week_status = click_period(
            period_name="上週",
            button_xpath=last_week_button_xpath,
            reset_top=True
        )

        if last_week_status == "NO_DATA":
            print("上週暫無數據，跳過抓取上週資料")
            last_week_data = []
        else:
            print()
            # print("開始抓取上週資料...")
            last_week_data = extract_member_data(driver, login_account)
            print(f"上週資料筆數: {len(last_week_data)}")

        # ===== 查詢本週 =====
        this_week_status = click_period(
            period_name="本週",
            button_xpath=this_week_button_xpath,
            reset_top=False
        )

        if this_week_status == "NO_DATA":
            print("本週暫無數據，直接回傳空資料")
            this_week_data = []
        else:
            print()
            # print("開始抓取本週資料...")
            this_week_data = extract_member_data(driver, login_account)
            print(f"本週資料筆數: {len(this_week_data)}")

        return {
            "上週": last_week_data,
            "本週": this_week_data
        }

    except Exception as e:
        print(f"查詢遊戲會員報表失敗: {e}")

        import traceback
        traceback.print_exc()

        raise


@dataclass
class JZReportPlatform:
    key: str = "jz"
    collector: ReportCollector = field(default_factory=ReportCollector)

    browser_profile = "jz"
    proxy_profile = "jz"
    runner_kind = "non_batch"
    startup_probe = None
    login_url = URL
    output_filename = "JZ報表.xlsx"

    def workflow(self, driver, item) -> None:
        account = item.account_key
        driver.get(self.login_url)
        input_account_password(driver, account, account_password(item))
        time.sleep(5)
        close_announcement_popup(driver)
        navigate_to_account_report(driver)
        report_data = query_game_member_reports(driver, account)
        self.collector.add_account_report(
            login_account=account,
            report_data=report_data,
        )

    def export_results(self):
        rows = self.collector.snapshot()
        if not rows:
            return None
        global URL
        previous_url = URL
        try:
            # v2 already contains this JZ-specific Excel filename branch.
            URL = "https://3961kg0.jjl-game.com/agent/sign/in"
            return export_to_excel(rows)
        finally:
            URL = previous_url


def create_platform(platform: str) -> JZReportPlatform:
    if platform != "jz":
        raise ValueError(f"JZ 報表不支援平台：{platform}")
    return JZReportPlatform()

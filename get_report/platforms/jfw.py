from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup
from colorama import Fore, Style
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from core.logger import PRINT_LOCK as print_lock
from get_report.actions import ReportCollector, account_password

LOGIN_URL = "https://ad.5688.io/#/agent-login"
PERSONAL_URL = "https://ad.5688.io/#/agent/report-manage/agentReport"
XPATH_REPORT = "//div[@class='link-item' and .//div[text()='報表']]"
XPATH_LEDGER = "//div[@class='pk-radio-label-normal' and text()='總帳損益']"
XPATH_LAST_WEEK = "//div[@class='pk-radio-label-mini' and text()='上週']"
XPATH_SEARCH = "/html/body/div/div[2]/div/section/main/div[4]/div[3]/button"
PAGE_LOAD_MAX_RETRIES = 3
PAGE_LOAD_RETRY_WAIT_SECONDS = 2
CHROME_STARTUP_GROUP_SIZE = 2

class ProxyTunnelError(RuntimeError):
    """代理隧道連續重試後仍無法建立。"""


def load_page_with_tunnel_retry(
    driver,
    url: str,
    account_name: str,
    max_retries: int = PAGE_LOAD_MAX_RETRIES,
) -> None:
    """載入頁面；代理隧道失敗時進行有限次數重試。"""
    for attempt in range(1, max_retries + 1):
        try:
            driver.get(url)
            return
        except WebDriverException as error:
            if "ERR_TUNNEL_CONNECTION_FAILED" not in str(error):
                raise

            if attempt >= max_retries:
                raise ProxyTunnelError(
                    f"代理隧道連續 {max_retries} 次建立失敗，已停止處理此帳號"
                ) from None

            with print_lock:
                print(
                    Fore.YELLOW
                    + f"[{account_name}] 代理隧道建立失敗，{PAGE_LOAD_RETRY_WAIT_SECONDS} 秒後重試 "
                    f"({attempt}/{max_retries})"
                    + Style.RESET_ALL
                )
            time.sleep(PAGE_LOAD_RETRY_WAIT_SECONDS)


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

    raise RuntimeError("多次重試後仍無法載入登入頁面，請檢查網路連線")


def input_account_password(driver, account, password):
    """輸入指定帳密"""
    wait = WebDriverWait(driver, 10)

    acc_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, "//input[@placeholder='請輸入帳號']")
    ))
    acc_input.clear()
    acc_input.send_keys(account)

    pwd_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, "//input[@placeholder='請輸入密碼']")
    ))
    pwd_input.clear()
    pwd_input.send_keys(password)

    print(f" 已輸入帳號：{account}")


def click_login_button(driver):
    """
    自動點擊登入按鈕
    """
    wait = WebDriverWait(driver, 10)
    login_btn = wait.until(EC.element_to_be_clickable((
        By.CSS_SELECTOR,
        "button.login-btn.el-button"
    )))
    login_btn.click()


def dismiss_new_password_dialog(driver):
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
        # print("偵測到「設定新密碼」彈窗，已透過 JS 關閉")
        time.sleep(1)
    except Exception:
        pass  # 沒有出現彈窗，正常繼續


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


def wait_for_loading(driver, timeout=20):
    """等待所有 loading 遮罩消失（全螢幕 + 局部）"""
    try:
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".el-loading-mask")
            )
        )
    except Exception:
        pass  # 若遮罩本來就不存在，忽略


def click_radio_by_value(driver, value, timeout=10):
    """
    透過 radio 的 value 自動點擊 ElementUI 的 radio。

    :param driver: Selenium WebDriver
    :param value: <input value="xxx"> 的值，例如 "lastweek"
    :param timeout: 等待秒數
    """

    wait = WebDriverWait(driver, timeout)
    wait_for_loading(driver, timeout)  # 等待可能的 loading 遮罩消失
    # 1. 找到 input[value=目標]
    input_el = wait.until(
        EC.presence_of_element_located(
            (By.CSS_SELECTOR, f"input.el-radio__original[value='{value}']")
        )
    )
    wait_for_loading(driver, timeout)  # 再等一次，確保元素完全可互動
    # 2. 找到上層 label（ElementUI radio 結構固定）
    label_el = input_el.find_element(By.XPATH, "./ancestor::label")

    # 3. 如果已打勾，就不用點
    if "is-checked" in label_el.get_attribute("class"):
        # print(f"✔ Radio 已經被打勾：{value}")
        return

    # 4. 點擊 label（ElementUI 必須點 label 才會變 checked）
    driver.execute_script("arguments[0].click();", label_el)


def click_search_button(driver, timeout=10):
    """
    使用你提供的 XPath 點擊 <div class='reser'>立即查詢</div>
    """

    xpath = "//div[@class='reser' and text()='立即查詢']"

    wait = WebDriverWait(driver, timeout)
    wait_for_loading(driver, timeout)  # 等待可能的 loading 遮罩消失
    # 等到元素可點擊
    btn = wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))

    # 使用 JS click 確保能點擊成功
    driver.execute_script("arguments[0].click();", btn)


def parse_agent_report(driver, week_type="上週", account=None):
    """
    解析代理報表資料

    :param driver: Selenium WebDriver
    :param week_type: 報表週期，"本週" 或 "上週"
    :param account: 帳號名稱（可選）
    """
    # 等待頁面載入完成
    time.sleep(3)

    # 取得頁面 HTML
    html = driver.page_source
    soup = BeautifulSoup(html, 'html.parser')

    # 檢查是否有「無資料」圖片
    no_content_img = soup.find('img', {'src': lambda x: x and 'icon_no content' in x})
    if no_content_img:
        print(f"{week_type}無資料")
        return []

    # 找到個人數據面板容器
    container = soup.find('div', {'class': 'top-count-container'})
    if not container:
        print(f"{week_type}：找不到資料容器")
        return []

    data = {'報表週期': week_type}

    # 加入帳號資訊
    if account:
        data['帳號'] = account

    # 找到所有 squarePanel-item
    panel_items = container.find_all('div', {'class': 'squarePanel-item'})

    for item in panel_items:
        try:
            # 取得標題
            title_elem = item.find('div', {'class': 'item-text1'})
            if not title_elem:
                continue
            title = title_elem.text.strip()

            # 取得數值
            value_elem = item.find('div', {'class': 'item-text2'})
            if not value_elem:
                continue

            # 取得所有直接子 span
            all_direct_spans = value_elem.find_all('span', recursive=False)

            if all_direct_spans:
                outer_span = all_direct_spans[0]
                inner_spans = outer_span.find_all('span', recursive=False)

                if len(inner_spans) >= 2:
                    # 有整數和小數部分
                    integer_part = inner_spans[0].text.strip().replace(',', '')
                    decimal_part = inner_spans[1].text.strip()
                    value = integer_part + decimal_part
                elif len(inner_spans) == 1:
                    value = inner_spans[0].text.strip().replace(',', '')
                else:
                    value = outer_span.text.strip().replace(',', '')

                # 檢查是否有百分比符號（第二個直接子 span）
                if len(all_direct_spans) >= 2 and all_direct_spans[-1].text.strip() == '%':
                    value = value + '%'
            else:
                value = value_elem.text.strip().replace(',', '')

            data[title] = value

        except Exception as e:
            print(f"解析項目時發生錯誤: {e}")
            continue

    if len(data) > 1:
        return [data]
    return []


def save_results_to_excel(all_results):
    """
    將所有結果儲存到 Excel 檔案,本週和上週分開工作表
    """
    # 取得桌面路徑
    desktop_path = Path.home() / "Desktop"

    # 產生檔案名稱
    filename = "JFW報表.xlsx"
    filepath = desktop_path / filename

    # 分離本週和上週資料
    lastweek_data = [r for r in all_results if r.get('報表週期') == '上週']
    curweek_data = [r for r in all_results if r.get('報表週期') == '本週']

    # 轉換為 DataFrame
    df_last = pd.DataFrame(lastweek_data)
    df_cur = pd.DataFrame(curweek_data)

    # 移除報表週期欄位(因為已經用工作表名稱區分)
    if not df_last.empty:
        df_last = df_last.drop('報表週期', axis=1, errors='ignore')
    if not df_cur.empty:
        df_cur = df_cur.drop('報表週期', axis=1, errors='ignore')

    # 定義欄位順序
    column_order = [
        '帳號',
        '注單筆數', '投注金額', '有效投注',
        '玩家輸贏', '玩家退水', '玩家盈虧',
        '應收下線', '佔成金額', '負擔退水',
        '賺取退水', '個人盈虧', '上繳貨量',
        '貨量佔比', '應繳上級'
    ]

    # 調整上週資料欄位順序
    if not df_last.empty:
        existing_cols_last = [col for col in column_order if col in df_last.columns]
        df_last = df_last[existing_cols_last]

    # 調整本週資料欄位順序
    if not df_cur.empty:
        existing_cols_cur = [col for col in column_order if col in df_cur.columns]
        df_cur = df_cur[existing_cols_cur]

    # 將上週和本週資料合併到同一個 DataFrame
    # 在本週資料前加入空行分隔
    combined_data = []
    all_columns = []

    # 收集所有可能的欄位
    if not df_last.empty:
        all_columns = list(df_last.columns)
    if not df_cur.empty and not all_columns:
        all_columns = list(df_cur.columns)

    if not df_last.empty:
        # 加入上週標題行
        header_data = {col: '上週' if col == all_columns[0] else '' for col in all_columns}
        header_row = pd.DataFrame([header_data], columns=all_columns)
        combined_data.append(header_row)
        combined_data.append(df_last)

    if not df_cur.empty:
        # 加入空行和本週標題
        if combined_data:
            # 空行
            empty_data = {col: '' for col in all_columns}
            empty_row = pd.DataFrame([empty_data], columns=all_columns)
            combined_data.append(empty_row)
            # 再加一個空行
            combined_data.append(pd.DataFrame([empty_data], columns=all_columns))

        # 本週標題
        header_data = {col: '本週' if col == all_columns[0] else '' for col in all_columns}
        header_row = pd.DataFrame([header_data], columns=all_columns)
        combined_data.append(header_row)
        combined_data.append(df_cur)

    if combined_data:
        df_final = pd.concat(combined_data, ignore_index=True)

        # 加入上週和本週的玩家退水、應收下線總計
        total_columns = ('應收下線', '應繳上級')

        if not df_last.empty and any(col in df_last.columns for col in total_columns):
            # 計算上週總計
            lastweek_totals = {
                col: pd.to_numeric(df_last[col], errors='coerce').sum()
                for col in total_columns
                if col in df_last.columns
            }
            total_data_last = {
                col: (
                    '上週總計' if col == all_columns[0]
                    else f'{lastweek_totals[col]:.2f}' if col in lastweek_totals
                    else ''
                )
                for col in all_columns
            }
            total_row_last = pd.DataFrame([total_data_last], columns=all_columns)

            # 找到上週資料的結束位置並插入總計行
            last_week_end_idx = len(df_last) + 1  # +1 因為有標題行
            df_final = pd.concat([
                df_final.iloc[:last_week_end_idx],
                total_row_last,
                df_final.iloc[last_week_end_idx:]
            ], ignore_index=True)

        if not df_cur.empty and any(col in df_cur.columns for col in total_columns):
            # 計算本週總計
            curweek_totals = {
                col: pd.to_numeric(df_cur[col], errors='coerce').sum()
                for col in total_columns
                if col in df_cur.columns
            }
            total_data_cur = {
                col: (
                    '本週總計' if col == all_columns[0]
                    else f'{curweek_totals[col]:.2f}' if col in curweek_totals
                    else ''
                )
                for col in all_columns
            }
            total_row_cur = pd.DataFrame([total_data_cur], columns=all_columns)

            # 在最後加入本週總計
            df_final = pd.concat([df_final, total_row_cur], ignore_index=True)

        # 儲存為單一工作表的 Excel
        df_final.to_excel(filepath, index=False, engine='openpyxl')

        print(f" Excel 已儲存至桌面: {filepath}")
        if not df_last.empty:
            print(f"上週資料: {len(df_last)} 筆")
            if '應繳上級' in df_last.columns:
                lastweek_rebate_total = pd.to_numeric(df_last['應繳上級'], errors='coerce').sum()
                print(f"上週應繳上級總計: {lastweek_rebate_total:.2f}")
            if '應收下線' in df_last.columns:
                lastweek_total = pd.to_numeric(df_last['應收下線'], errors='coerce').sum()
                print(f"上週應收下線總計: {lastweek_total:.2f}")
        if not df_cur.empty:
            print(f"本週資料: {len(df_cur)} 筆")
            if '應繳上級' in df_cur.columns:
                curweek_rebate_total = pd.to_numeric(df_cur['應繳上級'], errors='coerce').sum()
                print(f"本週應繳上級總計: {curweek_rebate_total:.2f}")
            if '應收下線' in df_cur.columns:
                curweek_total = pd.to_numeric(df_cur['應收下線'], errors='coerce').sum()
                print(f"本週應收下線總計: {curweek_total:.2f}")
    else:
        print("沒有資料可儲存")
        return None

    return str(filepath)


@dataclass
class JFWReportPlatform:
    key: str = "jfw"
    collector: ReportCollector = field(default_factory=ReportCollector)

    browser_profile = "jfw"
    proxy_profile = "jfw"
    runner_kind = "startup_event"
    output_filename = "JFW報表.xlsx"

    def startup_probe(self, driver, item) -> None:
        load_page_with_tunnel_retry(driver, LOGIN_URL, item.account_key)
        ensure_login_page_loaded(driver)

    def workflow(self, driver, item) -> None:
        account = item.account_key
        input_account_password(driver, account, account_password(item))
        time.sleep(1)
        click_login_button(driver)
        time.sleep(5)
        dismiss_new_password_dialog(driver)
        close_announcement_popup(driver)

        load_page_with_tunnel_retry(driver, PERSONAL_URL, account)
        time.sleep(5)

        print(f"[{account}] 開始查詢【上週】報表...")
        click_radio_by_value(driver, "lastweek")
        time.sleep(2)
        click_search_button(driver)
        time.sleep(5)
        last_week = parse_agent_report(driver, week_type="上週", account=account)
        if last_week:
            self.collector.extend_rows(last_week)

        print(f"[{account}] 開始查詢【本週】報表...")
        click_radio_by_value(driver, "curweek")
        time.sleep(2)
        click_search_button(driver)
        time.sleep(5)
        this_week = parse_agent_report(driver, week_type="本週", account=account)
        if this_week:
            self.collector.extend_rows(this_week)

    def export_results(self):
        rows = self.collector.snapshot()
        return save_results_to_excel(rows) if rows else None


def create_platform(platform: str) -> JFWReportPlatform:
    if platform != "jfw":
        raise ValueError(f"JFW 報表不支援平台：{platform}")
    return JFWReportPlatform()

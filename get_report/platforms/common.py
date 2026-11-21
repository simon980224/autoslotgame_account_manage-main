from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from get_report.actions import ReportCollector, account_password

# v2 active/default URL; adapters select FIN or PLUS explicitly.
URL = "https://admin.fin88.app"


def wait_for_loading(driver, timeout=20):
    """等待所有 loading 遮罩消失"""
    try:
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located(
                (By.CSS_SELECTOR, ".el-loading-mask")
            )
        )
    except Exception:
        pass  # 若遮罩本來就不存在，忽略


def input_account_password(driver, account, password):
    """
    輸入指定帳密並點擊登入按鈕
    """
    wait = WebDriverWait(driver, 60)

    acc_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, "//input[@id='form_item_account']")
    ))
    acc_input.clear()
    acc_input.send_keys(account)

    pwd_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, "//input[@id='form_item_password']")
    ))
    pwd_input.clear()
    pwd_input.send_keys(password)
    time.sleep(1)  # 等待 1 秒，避免輸入過快被偵測

    login_btn = wait.until(EC.element_to_be_clickable((
        By.XPATH,
        "//button/span[text()='登 錄']/parent::button"
    )))
    login_btn.click()
    wait_for_loading(driver)


def close_announcement_popup(driver, wait_seconds=3.0):
    """
    點擊公告彈窗中的「確認」按鈕，讓網站正常處理關閉事件。
    """
    print("檢查是否有公告彈窗...")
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

    if closed_count:
        print(f"關閉 {closed_count} 個公告彈窗")

    return closed_count


def navigate_to_account_report(driver):
    """
    導航到帳務報表頁面
    """
    try:
        print("正在點擊「帳務報表」...")
        wait = WebDriverWait(driver, 20)

        # 點擊「帳務報表」選單
        account_report = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//span[contains(@class, 'vben-simple-menu-sub-title') and text()='帳務報表']"))
        )
        account_report.click()
        # print("已點擊「帳務報表」")
        wait_for_loading(driver)
        time.sleep(2)

        # print("成功進入帳務報表頁面！")

    except Exception as e:
        print(f"導航到帳務報表失敗: {e}")
        raise


def extract_member_data(driver, login_account):
    """
    抓取遊戲會員報表中與登入帳號相同的代理彙總資料。
    """
    try:
        print("正在抓取報表資料...")
        wait_for_loading(driver)
        time.sleep(3)  # 等待資料載入完成

        # 找到所有會員行 - 使用更精確的 XPath,只抓取 my-table-row-box 下的直接子元素
        member_rows = driver.find_elements(By.XPATH, "//div[contains(@class, 'my-table-row-box')]/div[contains(@class, 'my-table-row')]")
        print(f"找到 {len(member_rows)} 筆會員資料行")

        data_list = []

        for row in member_rows:
            try:
                # 第一欄格式例如「$$\nSA8868」，最後一行才是登入帳號。
                identity_cell = row.find_element(
                    By.XPATH,
                    "(./div[contains(@class, 'my-table-cell')])[1]"
                )
                identity_parts = [
                    part.strip()
                    for part in identity_cell.text.splitlines()
                    if part.strip()
                ]
                if not identity_parts:
                    continue

                account = identity_parts[-1]
                if account.casefold() != login_account.strip().casefold():
                    continue

                name_account_text = "\n".join(identity_parts)

                # 抓取代理層級
                agent_level = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='代理層級']]/div[2]").text.strip()

                # 抓取注單筆數
                order_count = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='注單筆數']]/div[2]").text.strip()

                # 抓取下注金額
                bet_amount = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='下注金額']]/div[2]").text.strip()

                # 抓取有效投注
                valid_bet = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='有效投注']]/div[2]").text.strip()

                # 抓取會員輸贏 (可能包含 span 標籤)
                member_result_div = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='會員輸贏']]/div[2]")
                member_result = member_result_div.text.strip()

                # 抓取會員退水
                member_rebate = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='會員退水']]/div[2]").text.strip()

                # 抓取個人佔成
                personal_share = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='個人佔成']]/div[2]").text.strip()

                # 抓取原始退水
                original_rebate = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='原始退水']]/div[2]").text.strip()

                # 抓取個人退水 (可能包含 span 標籤)
                personal_rebate_div = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='個人退水']]/div[2]")
                personal_rebate = personal_rebate_div.text.strip()

                # 抓取應收下線
                receivable = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='應收下線']]/div[2]").text.strip()

                # 網頁欄位叫「應繳上線」，匯出時統一命名為「應繳上級」
                upstream_payable = row.find_element(
                    By.XPATH,
                    ".//div[contains(@class, 'my-table-cell')][.//div[text()='應繳上線']]/div[2]"
                ).text.strip()

                # 抓取個人盈虧 (可能包含 span 標籤)
                personal_profit_div = row.find_element(By.XPATH, ".//div[contains(@class, 'my-table-cell')][.//div[text()='個人盈虧']]/div[2]")
                personal_profit = personal_profit_div.text.strip()

                member_data = {
                    "姓名帳號": name_account_text,
                    "代理層級": agent_level,
                    "注單筆數": order_count,
                    "下注金額": bet_amount,
                    "有效投注": valid_bet,
                    "會員輸贏": member_result,
                    "會員退水": member_rebate,
                    "個人佔成": personal_share,
                    "原始退水": original_rebate,
                    "個人退水": personal_rebate,
                    "應收下線": receivable,
                    "應繳上級": upstream_payable,
                    "個人盈虧": personal_profit
                }
                data_list.append(member_data)
                break

            except Exception as e:
                print(f"抓取某筆資料時發生錯誤: {e}")
                import traceback
                traceback.print_exc()
                continue

        print(f"成功抓取 {len(data_list)} 筆有效資料")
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
        elif URL == "https://admin.plus1688.com":
            file_name = "普拉斯報表.xlsx"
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
        headers = ["週期", "登入帳號", "姓名帳號", "代理層級", "注單筆數", "下注金額", "有效投注", "會員輸贏", "會員退水", "個人佔成", "原始退水", "個人退水", "應收下線", "應繳上級", "個人盈虧"]
        ws.append(headers)

        # 設定標題樣式
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_alignment

        # 寫入上週資料（所有帳號）
        last_week_total = 0
        last_week_upstream_total = 0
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
                        data["原始退水"],
                        data["個人退水"],
                        data["應收下線"],
                        data["應繳上級"],
                        data["個人盈虧"]
                    ])
                    # 累加應收下線（處理逗號和正負號）
                    try:
                        receivable_value = float(data["應收下線"].replace(",", ""))
                        last_week_total += receivable_value
                    except:
                        pass
                    # 累加應繳上級（處理逗號和正負號）
                    try:
                        upstream_value = float(data["應繳上級"].replace(",", ""))
                        last_week_upstream_total += upstream_value
                    except:
                        pass

        # 加入上週總計行
        ws.append([
            "上週",
            "總計",
            "",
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
            f"{last_week_upstream_total:,.2f}",
            ""
        ])

        # 空一行
        ws.append(["", "", "", "", "", "", "", "", "", "", "", "", "", "", ""])

        # 寫入本週資料（所有帳號）
        this_week_total = 0
        this_week_upstream_total = 0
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
                        data["原始退水"],
                        data["個人退水"],
                        data["應收下線"],
                        data["應繳上級"],
                        data["個人盈虧"]
                    ])
                    # 累加應收下線（處理逗號和正負號）
                    try:
                        receivable_value = float(data["應收下線"].replace(",", ""))
                        this_week_total += receivable_value
                    except:
                        pass
                    # 累加應繳上級（處理逗號和正負號）
                    try:
                        upstream_value = float(data["應繳上級"].replace(",", ""))
                        this_week_upstream_total += upstream_value
                    except:
                        pass

        # 加入本週總計行
        ws.append([
            "本週",
            "總計",
            "",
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
            f"{this_week_upstream_total:,.2f}",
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
    查詢遊戲會員報表：點擊遊戲會員報表 → 上週查詢 → 本週查詢
    """
    # 定義絕對 XPath
    last_week_button_xpath = "/html/body/div[1]/section/section/section/div[3]/div/div/div/div/div[3]/form/div/div[2]/div/div/div[2]/div/div/div/div/div/button[4]"
    this_week_button_xpath = "/html/body/div[1]/section/section/section/div[3]/div/div/div/div/div[3]/form/div/div[2]/div/div/div[2]/div/div/div/div/div/button[3]"
    search_xpath = "/html/body/div[1]/section/section/section/div[3]/div/div/div/div/div[3]/form/div/div[5]/div/div/div/div/div/div/button[2]"

    try:
        wait = WebDriverWait(driver, 30)

        # ===== 點擊「遊戲會員報表」 =====
        # print("\n正在點擊「遊戲代理報表」...")
        # game_member_report = wait.until(
        #     EC.element_to_be_clickable((By.XPATH, "//label[contains(@class, 'ant-radio-button-wrapper')]//span[text()='遊戲代理報表']"))
        # )
        # game_member_report.click()
        # # print("✅ 已點擊「遊戲代理報表」")
        # time.sleep(3)

        # ===== 查詢上週 =====
        # print("\n正在點擊「上週」按鈕...")
        last_week_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, last_week_button_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", last_week_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", last_week_button)
        # print("✅ 已點擊「上週」")
        wait_for_loading(driver)
        time.sleep(2)

        # print("正在點擊「查詢」按鈕(上週)...")
        query_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, search_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", query_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", query_button)
        # print("✅ 已執行上週查詢")
        wait_for_loading(driver)
        time.sleep(5)

        # 抓取上週資料
        print("\n開始抓取上週資料...")
        last_week_data = extract_member_data(driver, login_account)
        print(f"上週資料筆數: {len(last_week_data)}")

        # ===== 查詢本週 =====
        print("\n正在點擊「本週」按鈕...")
        this_week_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, this_week_button_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", this_week_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", this_week_button)
        # print("✅ 已點擊「本週」")
        wait_for_loading(driver)
        time.sleep(2)

        # print("正在點擊「查詢」按鈕(本週)...")
        query_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, search_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", query_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", query_button)
        # print("✅ 已執行本週查詢")
        wait_for_loading(driver)
        time.sleep(5)

        # 抓取本週資料
        # print("\n開始抓取本週資料...")
        this_week_data = extract_member_data(driver, login_account)
        # print(f"本週資料筆數: {len(this_week_data)}")

        # print("\n✅ 遊戲會員報表查詢完成！")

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
class CommonReportPlatform:
    key: str
    login_url: str
    output_selector_url: str
    output_filename: str
    collector: ReportCollector = field(default_factory=ReportCollector)

    browser_profile = "common"
    proxy_profile = "common"
    runner_kind = "batch"
    startup_probe = None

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
            # Reuse the exact v2 exporter and its established filename branches.
            URL = self.output_selector_url
            return export_to_excel(rows)
        finally:
            URL = previous_url


_COMMON_PLATFORMS = {
    "fin": {
        "login_url": "https://admin.fin88.app",
        "output_selector_url": "https://admin.fin88.app",
        "output_filename": "FIN報表.xlsx",
    },
    "plus": {
        # This is the PLUS URL present in the verified v2 source comment.
        "login_url": "https://admin.plus-win.vip",
        # v2's exporter names PLUS via this existing selector branch.
        "output_selector_url": "https://admin.plus1688.com",
        "output_filename": "普拉斯報表.xlsx",
    },
}


def create_platform(platform: str) -> CommonReportPlatform:
    try:
        values = _COMMON_PLATFORMS[platform]
    except KeyError as error:
        raise ValueError(f"Common 報表不支援平台：{platform}") from error
    return CommonReportPlatform(key=platform, **values)

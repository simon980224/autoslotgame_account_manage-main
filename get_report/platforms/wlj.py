from __future__ import annotations

import os
import time
import traceback
from dataclasses import dataclass, field

from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from get_report.actions import ReportCollector, account_password

URL = "https://ogwag88.com/#/login"


def input_account_password(driver, account, password):
    """
    輸入指定帳密
    """
    # === 2️⃣ 定位 XPath ===
    account_xpath = "//label[contains(text(),'帳號')]/input[@type='text']"
    password_xpath = "//label[contains(text(),'密碼')]/input[@type='password']"
    login_button_xpath = "//div[@class='button-block']/button[.//span[text()='登入']]"

    wait = WebDriverWait(driver, 10)

    acc_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, account_xpath)
    ))
    acc_input.clear()
    acc_input.send_keys(account)

    pwd_input = wait.until(EC.presence_of_element_located(
        (By.XPATH, password_xpath)
    ))
    pwd_input.clear()
    pwd_input.send_keys(password)
    time.sleep(1)  # 等待 1 秒，避免輸入過快被偵測
    """
    自動點擊登入按鈕
    """
    wait = WebDriverWait(driver, 10)
    login_btn = wait.until(EC.element_to_be_clickable((
        By.XPATH,
        login_button_xpath
    )))
    login_btn.click()


def close_announcement_popup(driver):
    """
    關閉公告彈窗(優先使用JS關閉,失敗則點擊按鈕)
    """
    print("檢查是否有公告彈窗...")
    closed_count = 0
    max_attempts = 5  # 最多嘗試關閉5個公告

    for attempt in range(max_attempts):
        try:
            wait = WebDriverWait(driver, 3)  # 縮短等待時間

            # 先嘗試用 JavaScript 直接移除所有 modal 彈窗和遮罩層
            try:
                js_result = driver.execute_script("""
                    var count = 0;
                    // 移除所有彈窗
                    var modals = document.querySelectorAll('.ant-modal-wrap');
                    modals.forEach(function(modal) {
                        modal.style.display = 'none';
                        modal.remove();
                        count++;
                    });
                    // 移除所有遮罩層
                    var masks = document.querySelectorAll('.ant-modal-mask');
                    masks.forEach(function(mask) {
                        mask.style.display = 'none';
                        mask.remove();
                    });
                    // 移除 body 的 overflow hidden 樣式(恢復滾動)
                    document.body.style.overflow = '';
                    return count;
                """)

                if js_result > 0:
                    closed_count += js_result
                    # print(f"已用 JS 關閉 {js_result} 個公告彈窗")
                    time.sleep(1)  # 短暫等待
                    continue
            except Exception as js_error:
                print(f"JS 關閉失敗,改用點擊: {js_error}")

            # 如果 JS 無法關閉,嘗試點擊新版公告彈窗按鈕
            try:
                close_button = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//div[contains(@class, 'ant-modal')]//button[contains(@class, 'ant-btn-primary')][.//span[text()='確 認']]"))
                )
                close_button.click()
                closed_count += 1
                # print(f"已點擊關閉第 {closed_count} 個公告彈窗(新版)")
                time.sleep(1.5)  # 等待下一個彈窗出現
                continue
            except:
                # 如果新版彈窗不存在,嘗試舊版
                try:
                    close_button = wait.until(
                        EC.element_to_be_clickable((By.XPATH, "//button[.//span[text()='確 認']]"))
                    )
                    close_button.click()
                    closed_count += 1
                    # print(f"已點擊關閉第 {closed_count} 個公告彈窗(舊版)")
                    time.sleep(1.5)  # 等待下一個彈窗出現
                    continue
                except:
                    # 沒有更多彈窗了
                    break
        except:
            # 沒有更多彈窗了
            break


def navigate_to_account_report(driver):
    """
    導航到帳務報表頁面
    """
    try:
        wait = WebDriverWait(driver, 20)
        agent_revenue_split_xpath = (
            "//li/a[./div[contains(@class, 'collapse-li-text') "
            "and normalize-space()='代理拆帳報表']]"
        )

        # 先檢查並點擊側邊欄按鈕（如果需要）
        try:
            # print("檢查側邊欄狀態...")
            sidebar_button = WebDriverWait(driver, 3).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(@class, 'sidebar-back-icon')]"))
            )
            # 如果找到按鈕，點擊以展開側邊欄
            sidebar_button.click()
            # print("已點擊側邊欄按鈕以展開選單")
            time.sleep(3)
        except:
            # 側邊欄已經展開或按鈕不存在，繼續執行
            print("側邊欄已展開或無需操作")

        # 检�查並點擊「報表」選單（如果需要）
        try:
            # print("檢查「報表」選單狀態...")
            # 先嘗試找「代理拆帳報表」，檢查是否存在且可見
            need_to_click_report = True
            try:
                agent_split_link = WebDriverWait(driver, 2).until(
                    EC.presence_of_element_located((By.XPATH, agent_revenue_split_xpath))
                )
                # 檢查元素是否真正可見
                if agent_split_link.is_displayed():
                    # print("「報表」選單已展開（子選單可見）")
                    need_to_click_report = False
                else:
                    # print("「報表」選單未展開（子選單不可見）")
                    pass
            except:
                # print("「報表」選單未展開（找不到子選單）")
                pass

            # 如果需要點擊「報表」展開
            if need_to_click_report:
                # print("正在點擊「報表」展開選單...")

                # 嘗試多種定位方式
                selectors = [
                    "//a[@id='/report' and contains(@class, 'memberSpan')]",
                    "//a[@id='/report']",
                    "//a[contains(@class, 'memberSpan') and contains(., '報表')]"
                ]

                report_menu = None
                for selector in selectors:
                    try:
                        report_menu = wait.until(EC.presence_of_element_located((By.XPATH, selector)))
                        # print(f"✓ 找到報表元素，使用選擇器: {selector}")
                        break
                    except:
                        continue

                if not report_menu:
                    raise Exception("無法定位到「報表」選單元素")

                # 檢查元素狀態
                # print(f"元素是否顯示: {report_menu.is_displayed()}")
                # print(f"元素是否啟用: {report_menu.is_enabled()}")

                # 移除可能阻擋的遮罩層
                driver.execute_script("""
                    // 移除所有可能的遮罩層
                    var overlays = document.querySelectorAll('.ant-modal-mask, .modal-mask, [class*="mask"]');
                    overlays.forEach(function(el) { el.remove(); });

                    // 確保元素可點擊
                    var element = arguments[0];
                    element.style.pointerEvents = 'auto';
                    element.style.visibility = 'visible';
                    element.style.display = 'block';
                """, report_menu)

                time.sleep(1)

                # 嘗試多種點擊方式
                click_success = False

                # 方法1: JavaScript 直接點擊
                try:
                    driver.execute_script("arguments[0].click();", report_menu)
                    # print("✓ 方法1成功: JavaScript 點擊")
                    click_success = True
                except Exception as e:
                    print(f"✗ 方法1失敗: {e}")

                # 方法2: 觸發 mousedown 和 mouseup 事件
                if not click_success:
                    try:
                        driver.execute_script("""
                            var element = arguments[0];
                            var evt1 = new MouseEvent('mousedown', {bubbles: true, cancelable: true, view: window});
                            var evt2 = new MouseEvent('mouseup', {bubbles: true, cancelable: true, view: window});
                            var evt3 = new MouseEvent('click', {bubbles: true, cancelable: true, view: window});
                            element.dispatchEvent(evt1);
                            element.dispatchEvent(evt2);
                            element.dispatchEvent(evt3);
                        """, report_menu)
                        print("✓ 方法2成功: 模擬滑鼠事件")
                        click_success = True
                    except Exception as e:
                        print(f"✗ 方法2失敗: {e}")

                # 方法3: 移動到元素並點擊
                if not click_success:
                    try:
                        from selenium.webdriver.common.action_chains import ActionChains
                        actions = ActionChains(driver)
                        actions.move_to_element(report_menu).click().perform()
                        print("✓ 方法3成功: ActionChains 點擊")
                        click_success = True
                    except Exception as e:
                        print(f"✗ 方法3失敗: {e}")

                if click_success:
                    # print("已點擊「報表」選單")
                    time.sleep(2)
                    # 再次檢查子選單是否出現
                    try:
                        WebDriverWait(driver, 3).until(
                            EC.visibility_of_element_located((By.XPATH, agent_revenue_split_xpath))
                        )
                        # print("✓ 確認「報表」子選單已展開")
                    except:
                        print("⚠ 警告：子選單可能未正確展開")
                else:
                    raise Exception("所有點擊方法都失敗")
        except Exception as e:
            print(f"處理「報表」選單時發生錯誤: {e}")

        # 點擊「代理拆帳報表」
        # print("正在點擊「代理拆帳報表」...")
        agent_revenue_split = wait.until(
            EC.element_to_be_clickable((By.XPATH, agent_revenue_split_xpath))
        )
        agent_revenue_split.click()
        # print("已點擊「代理拆帳報表」")
        time.sleep(2)

        # 切換頁面後再次關閉可能出現的公告彈窗
        close_announcement_popup(driver)

        print("成功進入帳務報表頁面！")

    except Exception as e:
        print(f"導航到帳務報表失敗: {e}")
        raise


def extract_member_data(driver, login_account):
    """
    抓取遊戲代理報表資料（使用 bs4 動態解析欄位，不依賴硬編碼索引）
    回傳:包含所有代理資料的列表

    HTML 結構說明（tbody 內）：
      <tr>          ← 第 1 行：代理名稱（含 rowspan="1000" 的 <td class="agent">）
      <tr>          ← 第 2 行：欄位標題（全部是 <td>，無 <thead> 或 <th>）
      <tr class="bg-light-gray"> ← 中間行：各遊戲類型資料
      <tr>          ← 最後一行：「總計」行
    """
    try:
        print("正在抓取報表資料...")

        # 等待報表區塊出現
        try:
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.XPATH, "//div[contains(@class, 'table-gray') and contains(@class, 'table-mix')]"))
            )
            print("✓ 報表區塊已載入")
        except:
            print("⚠ 警告：未找到報表區塊，可能沒有資料")
            return []

        time.sleep(3)  # 額外等待確保資料完全載入

        # 用 bs4 解析整頁 HTML
        soup = BeautifulSoup(driver.page_source, "html.parser")

        # 找所有代理報表區塊
        agent_blocks = soup.select("div.table-gray.table-mix")
        if not agent_blocks:
            agent_blocks = soup.find_all(
                "div", class_=lambda c: c and "table-gray" in c and "table-mix" in c
            )
        print(f"找到 {len(agent_blocks)} 個代理報表區塊")

        if not agent_blocks:
            print("⚠ 找不到代理報表區塊")
            page_text = driver.page_source
            idx = page_text.find("table-gray")
            if idx == -1:
                print("  頁面 HTML 中找不到 'table-gray'，資料可能尚未渲染")
            else:
                print(f"  HTML 片段: {page_text[max(0,idx-50):idx+200]}")
            return []

        data_list = []

        for index, block in enumerate(agent_blocks):
            try:
                # 只抓第一筆（登入帳號本身）
                if index > 0:
                    break

                # 取代理名稱
                name_tag = block.find(class_=lambda c: c and "agent-name" in c)
                agent_name = name_tag.get_text(" ", strip=True) if name_tag else f"代理{index+1}"
                print(f"  處理代理: {agent_name}")

                table_tag = block.find("table")
                if not table_tag:
                    print(f"  ✗ 找不到 <table>，跳過")
                    continue

                tbody = table_tag.find("tbody")
                search_in = tbody if tbody else table_tag
                all_rows = search_in.find_all("tr", recursive=False)

                # ── 動態找欄位標題行 ──────────────────────────────────────
                # 結構：標題行的 <td> 直接包含純文字（"投注金額" 等），
                # 且不含 class="agent" 也不含 "總計"
                header_row = None
                for tr in all_rows:
                    tds = tr.find_all("td")
                    texts = [td.get_text(strip=True) for td in tds]
                    if "投注金額" in texts:
                        header_row = tr
                        break

                if not header_row:
                    print(f"  ✗ 找不到欄位標題行（含'投注金額'的 <tr>），跳過")
                    continue

                # 建立「欄位名稱 → 索引」對應表
                col_map = {}
                for i, td in enumerate(header_row.find_all("td")):
                    col_name = td.get_text(strip=True)
                    if col_name:
                        col_map[col_name] = i
                print(f"  → 欄位對應: {col_map}")

                # ── 找「總計」行 ──────────────────────────────────────────
                total_row = None
                for tr in all_rows:
                    tds = tr.find_all("td")
                    if tds and "總計" in tds[0].get_text(strip=True):
                        total_row = tr
                        break
                if total_row is None and all_rows:
                    total_row = all_rows[-1]
                    print("    ⚠ 未找到「總計」行，使用最後一行替代")

                if total_row is None:
                    print(f"  ✗ 找不到「總計」行，跳過")
                    continue

                cells = total_row.find_all("td")
                print(f"  → 總計行有 {len(cells)} 個單元格")

                def get_cell_value(col_name):
                    """依欄位名稱動態取值；欄位不存在時回傳空字串"""
                    if col_name not in col_map:
                        return ""
                    idx = col_map[col_name]
                    if idx >= len(cells):
                        return ""
                    cell = cells[idx]
                    int_tag = cell.find(class_="amount-int")
                    dec_tag = cell.find(class_="amount-dec")
                    if int_tag:
                        return int_tag.get_text(strip=True) + (dec_tag.get_text(strip=True) if dec_tag else "")
                    return cell.get_text(" ", strip=True).strip()

                agent_data = {
                    "代理帳號":      agent_name,
                    "投注金額":      get_cell_value("投注金額"),
                    "輸贏金額":      get_cell_value("輸贏金額"),
                    "輸贏比%":       get_cell_value("輸贏比%"),
                    "有效投注":      get_cell_value("有效投注"),
                    "洗碼比%":       get_cell_value("洗碼比%"),
                    "洗碼佣金":      get_cell_value("洗碼佣金"),
                    "總金額":        get_cell_value("總金額"),
                    "佔成%":         get_cell_value("佔成%"),
                    "交上線":        get_cell_value("交上線"),
                    "交上線有效投注": get_cell_value("交上線有效投注"),
                }
                print(f"  ✓ 成功抓取: {agent_name} - 交上線: {agent_data['交上線']}")
                data_list.append(agent_data)

            except Exception as e:
                print(f"  ✗ 抓取第 {index+1} 個代理資料時發生錯誤: {e}")
                traceback.print_exc()
                continue

        print(f"\n{'='*50}")
        print(f"成功抓取 {len(data_list)} 筆有效資料")
        print(f"{'='*50}")
        return data_list

    except Exception as e:
        print(f"抓取報表資料失敗: {e}")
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
        elif URL == "https://ogwag88.com/#/login":
            file_name = "王老吉報表.xlsx"
        else:
            file_name = "報表.xlsx"

        file_path = os.path.join(desktop_path, file_name)

        print(f"\n正在匯出 Excel 檔案到: {file_path}")

        # 創建新的工作簿
        wb = Workbook()
        ws = wb.active
        ws.title = "遊戲代理報表"

        # 標題樣式
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        header_alignment = Alignment(horizontal="center", vertical="center")

        # 寫入標題(加上週期欄位和帳號欄位)
        headers = ["週期", "登入帳號", "代理帳號", "投注金額", "輸贏金額", "輸贏比%", "有效投注", "洗碼比%", "洗碼佣金", "總金額", "佔成%", "交上線", "交上線有效投注"]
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
                        data.get("代理帳號", ""),
                        data.get("投注金額", ""),
                        data.get("輸贏金額", ""),
                        data.get("輸贏比%", ""),
                        data.get("有效投注", ""),
                        data.get("洗碼比%", ""),
                        data.get("洗碼佣金", ""),
                        data.get("總金額", ""),
                        data.get("佔成%", ""),
                        data.get("交上線", ""),
                        data.get("交上線有效投注", "")
                    ])
                    # 累加交上線（處理逗號和正負號）
                    try:
                        receivable_value = float(data.get("交上線", "0").replace(",", "").replace(" ", ""))
                        last_week_total += receivable_value
                    except:
                        pass

        # 加入上週總計行
        ws.append([
            "上週",
            "總交上線",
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
                        data.get("代理帳號", ""),
                        data.get("投注金額", ""),
                        data.get("輸贏金額", ""),
                        data.get("輸贏比%", ""),
                        data.get("有效投注", ""),
                        data.get("洗碼比%", ""),
                        data.get("洗碼佣金", ""),
                        data.get("總金額", ""),
                        data.get("佔成%", ""),
                        data.get("交上線", ""),
                        data.get("交上線有效投注", "")
                    ])
                    # 累加交上線（處理逗號和正負號）
                    try:
                        receivable_value = float(data.get("交上線", "0").replace(",", "").replace(" ", ""))
                        this_week_total += receivable_value
                    except:
                        pass

        # 加入本週總計行
        ws.append([
            "本週",
            "總交上線",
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
    查詢遊戲代理報表：點擊遊戲代理報表 → 上週查詢 → 本週查詢
    """
    # 定義按鈕 XPath
    last_week_button_xpath = "//button[contains(@class, 'quick-btn') and text()='上週']"
    this_week_button_xpath = "//button[contains(@class, 'quick-btn') and text()='本週']"
    search_xpath = "//button[contains(@class, 'search-pc-btn') and text()='查詢']"

    try:
        wait = WebDriverWait(driver, 30)

        # ===== 查詢上週 =====
        print("\n正在點擊「上週」按鈕...")
        last_week_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, last_week_button_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", last_week_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", last_week_button)
        print("已點擊「上週」")
        time.sleep(2)

        print("正在點擊「查詢」按鈕(上週)...")
        query_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, search_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", query_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", query_button)
        print("已執行上週查詢，等待資料載入...")
        time.sleep(8)  # 增加等待時間，確保資料完全載入

        # 抓取上週資料
        print("\n" + "="*50)
        print("開始抓取上週資料")
        print("="*50)
        last_week_data = extract_member_data(driver, login_account)
        print(f"\n上週資料筆數: {len(last_week_data)}")
        if len(last_week_data) == 0:
            print("⚠ 警告：上週沒有抓到任何資料！")

        # ===== 查詢本週 =====
        print("\n正在點擊「本週」按鈕...")
        this_week_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, this_week_button_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", this_week_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", this_week_button)
        print("已點擊「本週」")
        time.sleep(2)

        print("正在點擊「查詢」按鈕(本週)...")
        query_button = wait.until(
            EC.element_to_be_clickable((By.XPATH, search_xpath))
        )
        driver.execute_script("arguments[0].scrollIntoView(true);", query_button)
        time.sleep(1)
        driver.execute_script("arguments[0].click();", query_button)
        print("已執行本週查詢，等待資料載入...")
        time.sleep(8)  # 增加等待時間，確保資料完全載入

        # 抓取本週資料
        print("\n" + "="*50)
        print("開始抓取本週資料")
        print("="*50)
        this_week_data = extract_member_data(driver, login_account)
        print(f"\n本週資料筆數: {len(this_week_data)}")
        if len(this_week_data) == 0:
            print("⚠ 警告：本週沒有抓到任何資料！")

        print("\n✅ 遊戲代理報表查詢完成！")
        return {
            "上週": last_week_data,
            "本週": this_week_data
        }

    except Exception as e:
        print(f"查詢遊戲代理報表失敗: {e}")
        import traceback
        traceback.print_exc()
        raise


@dataclass
class WLJReportPlatform:
    key: str = "wlj"
    collector: ReportCollector = field(default_factory=ReportCollector)

    browser_profile = "wlj"
    proxy_profile = "wlj"
    runner_kind = "batch"
    startup_probe = None
    login_url = URL
    output_filename = "王老吉報表.xlsx"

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
        return export_to_excel(rows) if rows else None


def create_platform(platform: str) -> WLJReportPlatform:
    if platform != "wlj":
        raise ValueError(f"WLJ 報表不支援平台：{platform}")
    return WLJReportPlatform()

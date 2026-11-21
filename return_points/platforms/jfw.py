from __future__ import annotations

import datetime
import time
from dataclasses import dataclass, field

from colorama import Fore, Style
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from core.logger import PRINT_LOCK as print_lock
from return_points.actions import (
    AdjustmentFailed,
    PartialAdjustmentError,
    ReturnPointsCollector,
    account_password,
    jfw_adjustment_plan,
    target_amount,
)

LOGIN_URL = "https://ad.5688.io/#/agent-login"

def click_with_retry(driver, xpath, next_xpath, retries=3, delay=1):
    """嘗試點擊元素，如果下一個元素未出現則重試"""
    for attempt in range(retries):
        try:
            element = WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.XPATH, xpath)))
            time.sleep(0.5)
            element.click()
            WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.XPATH, next_xpath)))
            return True
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(delay)
            else:
                print(f"點擊失敗：{xpath}，錯誤資訊：{e}")
                return False

def wait_for_scroll_end(driver, timeout=10, interval=0.1):
    """等待滚动结束"""
    end_time = time.time() + timeout
    last_scroll_position = driver.execute_script("return window.pageYOffset;")
    while time.time() < end_time:
        time.sleep(interval)
        new_scroll_position = driver.execute_script("return window.pageYOffset;")
        if new_scroll_position == last_scroll_position:
            return True
        last_scroll_position = new_scroll_position
    return False

def log_info(message):
    with print_lock:
        print(Fore.CYAN + f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {message}" + Style.RESET_ALL)

def log_success(message):
    with print_lock:
        print(Fore.GREEN + f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {message}" + Style.RESET_ALL)

def log_warning(message):
    with print_lock:
        print(Fore.YELLOW + f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {message}" + Style.RESET_ALL)

def log_error(message):
    with print_lock:
        print(Fore.RED + f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {message}" + Style.RESET_ALL)

def log_loading_light(message):
    with print_lock:
        print(Fore.LIGHTBLUE_EX + f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {message}" + Style.RESET_ALL)

def log_important(message):
    with print_lock:
        print(Fore.LIGHTGREEN_EX + f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {message}" + Style.RESET_ALL)

def wait_for_element(driver, xpath, timeout=20, retries=3):
    """等待元素可見並可點擊，支援重試"""
    for i in range(retries):
        try:
            element = WebDriverWait(driver, timeout).until(
                EC.visibility_of_element_located((By.XPATH, xpath))
            )
            WebDriverWait(driver, timeout).until(
                EC.element_to_be_clickable((By.XPATH, xpath))
            )
            return element
        except Exception as e:
            print(f"嘗試 {i+1}/{retries} 失敗，錯誤：{e}")
            time.sleep(2)
    raise Exception(f"元素 {xpath} 在 {retries} 次嘗試後仍未找到！")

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
            log_success("登入頁面載入成功")
            return

        except Exception:
            log_warning(f"第 {attempt}/{max_retries} 次未偵測到登入按鈕，重新整理中...")
            driver.refresh()
            time.sleep(2)

    log_error("多次重試後仍無法載入登入頁面，請檢查網路連線")
    raise RuntimeError("多次重試後仍無法載入登入頁面，請檢查網路連線")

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

def login_to_system(driver, username_text, password_text):
    """登入系統"""
    loading_xpath = "/html/body/div[2]/div/p"
    loading_xpath2 = "/html/body/div[2]/div/i"
    driver.get("https://ad.5688.io/#/agent-login")
    driver.maximize_window()
    
    ensure_login_page_loaded(driver)
    
    username = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, '//input[@placeholder="請輸入帳號"]'))
    )
    username.click()
    time.sleep(0.5)
    username.clear()
    username.send_keys(username_text)

    password = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, '//input[@placeholder="請輸入密碼"]'))
    )
    password.click()
    time.sleep(0.5)
    password.clear()
    password.send_keys(password_text)

    login = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, '//button[contains(@class, "login-btn")]'))
    )
    login.click()

    time.sleep(5)
    log_loading_light("登入中...\n")
    time.sleep(8)

    # 若出現「設定新密碼」彈窗，用 JS 直接隱藏整個 dialog 元素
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
        # log_info("偵測到「設定新密碼」彈窗，已透過 JS 關閉")
        time.sleep(1)
    except Exception:
        pass  # 沒有出現彈窗，正常繼續

    try:
        current_url = driver.current_url
        log_info(f"當前頁面: {current_url}")
    except Exception as e:
        log_error(f"瀏覽器連接已斷開: {e}")
        raise
    
    return loading_xpath, loading_xpath2

def safe_click(driver, by, locator, retries=3):
    """封裝點擊操作，自動重試避免 stale element 錯誤"""
    wait = WebDriverWait(driver, 10)
    for attempt in range(retries):
        try:
            element = wait.until(EC.element_to_be_clickable((by, locator)))
            driver.execute_script("arguments[0].scrollIntoView(true);", element)
            element.click()
            return True
        except StaleElementReferenceException:
            print(f"⚠️ 第 {attempt+1} 次嘗試點擊失敗，重新尋找元素...")
    print("無法點擊元素，請檢查網頁狀態。")
    return False

def navigate_to_players(driver, loading_xpath, loading_xpath2):
    """導航到直屬玩家頁面，返回 True 表示有資料，False 表示無資料"""
    log_info("正在跳轉到帳戶管理頁面...")
    driver.get("https://ad.5688.io/#/agent/user-manage/agent-user")

    WebDriverWait(driver, 180).until(
        EC.presence_of_element_located((By.XPATH, '//*[@id="app"]'))
    )
    time.sleep(1)

    # 等待第一層 loading 消失
    WebDriverWait(driver, 180).until(
        EC.invisibility_of_element_located((By.XPATH, loading_xpath))
    )
    WebDriverWait(driver, 180).until(
        EC.invisibility_of_element_located((By.XPATH, loading_xpath2))
    )
    time.sleep(2)

    # 等待 loading mask 完全消失
    try:
        WebDriverWait(driver, 10).until(
            EC.invisibility_of_element_located((By.CLASS_NAME, "el-loading-mask"))
        )
    except:
        pass
    
    time.sleep(1)

    # 確認元素可見（直屬玩家）
    player = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, "/html/body/div[1]/div/div[2]/div[2]/section/section/main/div[4]/div[1]/div[1]/div[1]/div/div/div/div[3]"))
    )

    # 再次確認沒有 loading 遮罩
    try:
        WebDriverWait(driver, 5).until(
            EC.invisibility_of_element_located((By.CLASS_NAME, "el-loading-mask"))
        )
    except:
        pass

    # 避免因為側邊樹或重繪導致舊元素 stale，先重新定位再點擊
    time.sleep(1)
    log_loading_light("點選[直屬玩家]\n")
    try:
        player.click()
    except Exception:
        player = WebDriverWait(driver, 30).until(
            EC.element_to_be_clickable((By.XPATH, "/html/body/div[1]/div/div[2]/div[2]/section/section/main/div[4]/div[1]/div[1]/div[1]/div/div/div/div[3]"))
        )
        driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'center'});", player)
        driver.execute_script("arguments[0].click();", player)

    # 點擊後先等待頁簽切換與新內容載入，避免直接判斷到上一頁的資料狀態
    try:
        WebDriverWait(driver, 30).until(
            lambda d: d.execute_script(
                "var pane = document.getElementById('pane-gameUser');"
                "return !!pane && pane.getAttribute('aria-hidden') !== 'true' && pane.offsetParent !== null;"
            )
        )
    except TimeoutException:
        pass
    time.sleep(2)

    # 等待點擊後的 loading 消失
    WebDriverWait(driver, 180).until_not(
        EC.presence_of_element_located((By.XPATH, loading_xpath))
    )
    
    # 再次等待可能的 loading mask
    try:
        WebDriverWait(driver, 10).until(
            EC.invisibility_of_element_located((By.CLASS_NAME, "el-loading-mask"))
        )
    except TimeoutException:
        pass

    # 同時等待會員卡或「無內容」狀態出現，直接查 live DOM，避免 page_source 快照時機問題
    member_card_selector = 'div.strip-panel-container div.strip-panel-item'
    no_content_xpath = '//img[contains(@src, "icon_no content")]'

    try:
        WebDriverWait(driver, 10).until(
            lambda d: (
                d.find_elements(By.CSS_SELECTOR, member_card_selector)
                or any(
                    image.is_displayed()
                    for image in d.find_elements(By.XPATH, no_content_xpath)
                )
            )
        )
    except TimeoutException:
        log_warning("會員列表載入逾時，無法確認是否有會員資料")
        return False

    member_cards = driver.find_elements(By.CSS_SELECTOR, member_card_selector)
    if member_cards:
        return True

    log_warning("此帳號底下無會員資料，跳過處理")
    return False

def set_page_size_to_500(driver):
    """切換至 500 條/頁"""
    try:
        log_info("切換至 500 條/頁")
        page_dropdown = WebDriverWait(driver, 180).until(
            EC.element_to_be_clickable(
                (By.XPATH, '//footer//input[@placeholder="請選擇" and contains(@class,"el-input__inner")]'))
        )
        time.sleep(1)
        page_dropdown.click()

        page_option_500 = WebDriverWait(driver, 180).until(
            EC.element_to_be_clickable(
                (By.XPATH, '//li[contains(@class,"el-select-dropdown__item")][.//span[text()="500項/頁"]]'))
        )
        time.sleep(1)
        page_option_500.click()
        time.sleep(3)
        log_info("已切換至 500 條/頁")
        return True
    except Exception as e:
        log_error(f"切換至 500 條/頁失敗: {e}")
        return False

def process_member_add_balance(driver, account_name, member_balance, num, loading_xpath):
    """處理上分邏輯"""
    log_info(f"餘額：{member_balance} ，低於目標金額： {num} ，準備上分...")

    time.sleep(3)

    success = True
    
    if click_with_retry(driver,
                        '//button[contains(@class,"planeBtn")][.//span[text()="額度設定"]]',
                        '//div[contains(@class,"restBtn") and contains(normalize-space(),"點數分配")]'):
        log_info("點擊額度設定成功")
    else:
        log_warning("點擊額度設定失敗，已嘗試多次")
        success = False

    if click_with_retry(driver, '//div[contains(@class,"restBtn") and contains(normalize-space(),"點數分配")]',
                        '//input[contains(@class,"el-input__inner") and @placeholder="請輸入" and @type="text"]'):
        log_info("點擊點數分配成功")
    else:
        log_warning("點擊點數分配失敗，已嘗試多次")
        success = False

    try:
        adjust = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH,
                                        '//input[contains(@class,"el-input__inner") and @placeholder="請輸入" and @type="text"]'))
        )
        time.sleep(0.2)
        adjust.clear()
        time.sleep(0.2)
        adjust.send_keys(str(num - member_balance))
        time.sleep(0.2)
    except Exception as e:
        log_warning(f"調整餘額失敗：{e}")
        success = False

    if click_with_retry(driver,
                        '//div[contains(@class,"qdBtn") and normalize-space(text())="確認"]',
                        '//*[@id="app-main"]/section/main/div[2]/div[1]/div[2]'):
        # 點擊確認後，檢查是否出現「上級現金額度不足」錯誤訊息
        time.sleep(1)
        try:
            error_message = driver.find_element(By.XPATH, 
                '//div[@role="alert" and contains(@class, "el-message--error")]//p[contains(text(), "上級現金額度不足")]')
            if error_message:
                log_error(f"{account_name} 上分失敗：上級現金額度不足")
                raise AdjustmentFailed(f"{account_name} 上分失敗：上級現金額度不足")
        except AdjustmentFailed:
            raise  # 重新拋出 AdjustmentFailed 異常
        except:
            pass  # 沒有找到錯誤訊息，表示操作成功
        
        log_warning(f"{account_name} ，上分成功\n")
    else:
        log_warning(f"{account_name} ，上分失敗，已嘗試多次")
        success = False

    if success:
        WebDriverWait(driver, 180).until_not(
            EC.presence_of_element_located((By.XPATH, loading_xpath))
        )
        time.sleep(2)

    return success

def process_member_deduct_balance(driver, account_name, member_balance, num, loading_xpath):
    """處理扣分邏輯"""
    log_info(f"{account_name} 餘額 {member_balance} 大於 {num}，準備扣分")

    time.sleep(3)

    success = True

    if click_with_retry(driver,
                        '//button[contains(@class,"planeBtn")][.//span[text()="額度設定"]]',
                        '//div[contains(@class,"restBtn") and contains(normalize-space(),"點數分配")]'):
        log_info("點擊額度設定成功")
    else:
        log_warning("點擊額度設定失敗")
        success = False

    time.sleep(1)

    if click_with_retry(driver, '//div[contains(@class,"restBtn") and contains(normalize-space(),"點數分配")]',
                        '//span[@class="el-radio__input"][.//input[@value="2"]]/span[@class="el-radio__inner"]'):
        log_info("點擊點數分配成功")
    else:
        log_warning("點擊點數分配失敗")
        success = False

    time.sleep(1)

    if click_with_retry(driver,
                        '//span[@class="el-radio__input"][.//input[@value="2"]]/span[@class="el-radio__inner"]',
                        '//input[contains(@class,"el-input__inner") and @placeholder="請輸入" and @type="text"]'):
        log_info("點擊減少餘額成功")
    else:
        log_warning("點擊減少餘額失敗")
        success = False

    time.sleep(1)

    try:
        adjust = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH,
                                        '//input[contains(@class,"el-input__inner") and @placeholder="請輸入" and @type="text"]'))
        )
        time.sleep(0.2)
        adjust.clear()
        time.sleep(0.2)
        adjust.send_keys(str(member_balance - num))
        log_info("調整餘額成功")
    except Exception as e:
        log_warning(f"調整餘額失敗: {e}")
        success = False

    time.sleep(0.2)

    if click_with_retry(driver,
                        '//div[contains(@class,"qdBtn") and normalize-space(text())="確認"]',
                        '//*[@id="app-main"]/section/main/div[2]/div[1]/div[2]'):
        # 點擊確認後，檢查是否出現「上級現金額度不足」錯誤訊息
        time.sleep(1)
        try:
            error_message = driver.find_element(By.XPATH, 
                '//div[@role="alert" and contains(@class, "el-message--error")]//p[contains(text(), "上級現金額度不足")]')
            if error_message:
                log_error(f"{account_name} 扣分失敗：上級現金額度不足")
                raise AdjustmentFailed(f"{account_name} 扣分失敗：上級現金額度不足")
        except AdjustmentFailed:
            raise  # 重新拋出 AdjustmentFailed 異常
        except:
            pass  # 沒有找到錯誤訊息，表示操作成功
        
        log_warning(f"{account_name} ，扣分成功\n")
    else:
        log_warning(f"{account_name} ，扣分失敗")
        success = False

    if success:
        WebDriverWait(driver, 180).until_not(
            EC.presence_of_element_located((By.XPATH, loading_xpath))
        )
        time.sleep(2)

    return success

def return_to_players_page(driver):
    """返回玩家列表頁面"""
    log_important("返回代理帳號")
    driver.get("https://ad.5688.io/#/agent/user-manage/agent-user")
    time.sleep(4)

    log_important("跳轉[直屬玩家]頁面\n")

    max_attempts = 3
    attempt = 0
    clicked = False

    # 清除可能殘留的 v-modal 遮罩，避免擋住 tab 點擊
    try:
        driver.execute_script(
            "var m = document.querySelector('.v-modal'); if(m) m.style.display='none';"
        )
    except Exception:
        pass

    while attempt < max_attempts and not clicked:
        try:
            player = WebDriverWait(driver, 180).until(
                EC.element_to_be_clickable(
                    (By.XPATH, '//div[@role="tablist"]//div[@id="tab-gameUser"]'))
            )
            time.sleep(1)
            player.click()
            clicked = True
        except Exception as e:
            attempt += 1
            log_important(f"點擊直屬玩家失敗，嘗試 {attempt} 次")
            if attempt < max_attempts:
                time.sleep(2)
            else:
                log_important("點擊直屬玩家失敗，已達最大重試次數。")

    WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable(
            (By.XPATH, '//*[@id="app-main"]/section/footer/div[2]/div/span[2]/div/div/span/span/i'))
    )
    time.sleep(1)

def process_all_members(driver, num, loading_xpath):
    """處理所有會員的上下分邏輯"""
    all_success = True
    with print_lock:
        print("")
        print(Fore.MAGENTA + "腳本開始執行!\n" + Style.RESET_ALL)
    log_loading_light("重新整理頁面\n")

    # 計算目標金額範圍
    lower_bound = num - 50
    upper_bound = num + 49
    
    with print_lock:
        print(Fore.CYAN + f"目標金額範圍：{lower_bound} - {upper_bound}" + Style.RESET_ALL)
        print(Fore.CYAN + f"會員餘額在此範圍內將跳過處理\n" + Style.RESET_ALL)

    all_members_checked = False
    processed_accounts = set()  # 記錄已處理過的帳號

    # 清除可能殘留的 v-modal 遮罩
    try:
        driver.execute_script(
            "var m = document.querySelector('.v-modal'); if(m) m.style.display='none';"
        )
    except Exception:
        pass

    player = WebDriverWait(driver, 180).until(
        EC.element_to_be_clickable((By.XPATH, '//div[@role="tablist"]//div[@id="tab-gameUser"]'))
    )
    time.sleep(1)
    player.click()

    # 進入直屬玩家後立即切換為 500 條/頁，不再先掃描預設的 50 條/頁
    if not set_page_size_to_500(driver):
        raise AdjustmentFailed("無法切換至 500 條/頁")

    while not all_members_checked:
        try:
            WebDriverWait(driver, 180).until_not(
                EC.presence_of_element_located((By.XPATH, loading_xpath))
            )

            log_loading_light("正在取得會員帳號\n")
            time.sleep(5)

            accounts = WebDriverWait(driver, 180).until(
                EC.presence_of_all_elements_located(
                    (By.XPATH, '//*[@id="app-main"]/section/main/div[4]/div[2]/div/div/div[1]/div[1]/div[2]/div[2]'))
            )

            buttons = []
            for idx in range(1, 1000):
                try:
                    xpath = f'//*[@id="agent-bbox-id"]/div[2]/div/div[{idx}]/div[1]/div[3]/div[1]'
                    button = WebDriverWait(driver, 3).until(
                        EC.presence_of_element_located((By.XPATH, xpath))
                    )
                    buttons.append(button)
                except:
                    break

            if not accounts or not buttons:
                log_success("所有會員上分任務完成！\n")
                break

            processed = False
            skipped_accounts = set()

            for idx, (account, button) in enumerate(zip(accounts, buttons), start=1):
                try:
                    account_name = account.text.strip()

                    # 檢查是否已處理過此帳號
                    if account_name in processed_accounts:
                        log_info(f"{account_name} 已處理過，跳過")
                        continue

                    agent_type_xpath = f'//*[@id="agent-bbox-id"]/div[2]/div/div[{idx}]/div[1]/div[2]/div[1]/div[2]'
                    agent_type_element = WebDriverWait(driver, 180).until(
                        EC.presence_of_element_located((By.XPATH, agent_type_xpath))
                    )
                    agent_type = agent_type_element.text.strip()

                    if agent_type == "信用代理":
                        if account_name not in skipped_accounts:
                            skipped_accounts.add(account_name)
                        continue

                    balance_xpath = (
                        f'//*[@id="agent-bbox-id"]/div[2]/div/div[{idx}]'
                        f'//div[contains(@class,"strip-item-content")]'
                        f'[.//div[contains(@class,"strip-item-feild-label") and normalize-space()="現金點數"]]'
                        f'//div[contains(@class,"strip-item-des") and contains(@class,"normal")][1]'
                    )
                    balance_element = WebDriverWait(driver, 180).until(
                        EC.presence_of_element_located((By.XPATH, balance_xpath))
                    )
                    member_balance = int(float(balance_element.text.replace(",", "")))

                    # 檢查餘額是否在目標範圍內
                    if lower_bound <= member_balance <= upper_bound:
                        skipped_accounts.add(account_name)
                        processed_accounts.add(account_name)  # 記錄為已處理
                        log_info(f"{account_name} 餘額 {member_balance} 已在目標範圍 ({lower_bound}-{upper_bound}) 內，標記為已處理")
                        continue

                    # 不在範圍內，依餘額末兩位數計算目標金額（取到百位）
                    plan = jfw_adjustment_plan(member_balance, num)
                    target_amount = plan.actual_target
                    log_info(f"{account_name}，類型：『現金代理』，餘額: {member_balance}，目標金額: {target_amount}，開始處理")

                    # 處理上分
                    if member_balance < target_amount:
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
                        if wait_for_scroll_end(driver):
                            time.sleep(2)
                            button.click()
                            log_info(f"準備上分至 {target_amount}")
                        else:
                            log_info("滾動超時未結束")

                        add_success = process_member_add_balance(driver, account_name, member_balance, target_amount, loading_xpath)
                        if not add_success:
                            log_error(f"{account_name} 無法調整分數，請檢查頁面或權限")
                            raise AdjustmentFailed(f"{account_name} 上分調整失敗")
                        processed_accounts.add(account_name)  # 記錄為已處理
                        log_success(f"{account_name} 已完成上分並標記為已處理")
                        return_to_players_page(driver)

                        # 返回列表後分頁會回復預設值，需重新切換為 500 條/頁
                        if not set_page_size_to_500(driver):
                            raise AdjustmentFailed("無法切換至 500 條/頁")

                        processed = True
                        break

                    # 處理扣分
                    if member_balance > target_amount:
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
                        if wait_for_scroll_end(driver):
                            time.sleep(2)
                            button.click()
                            log_info(f"準備扣分至 {target_amount}")
                        else:
                            log_info("滾動超時未結束")

                        deduct_success = process_member_deduct_balance(driver, account_name, member_balance, target_amount, loading_xpath)
                        if not deduct_success:
                            log_error(f"{account_name} 無法調整分數，請檢查頁面或權限")
                            raise AdjustmentFailed(f"{account_name} 扣分調整失敗")
                        processed_accounts.add(account_name)  # 記錄為已處理
                        log_success(f"{account_name} 已完成扣分並標記為已處理")
                        return_to_players_page(driver)

                        # 返回列表後分頁會回復預設值，需重新切換為 500 條/頁
                        if not set_page_size_to_500(driver):
                            raise AdjustmentFailed("無法切換至 500 條/頁")

                        processed = True
                        break

                except AdjustmentFailed:
                    raise
                except StaleElementReferenceException as e:
                    log_error(f"{account_name} 處理失敗: 元素已過期，需要重新載入")
                    raise AdjustmentFailed(f"{account_name} 元素過期導致處理失敗")
                except Exception as e:
                    all_success = False
                    log_error(f"{account_name} 處理失敗: {str(e).split('Stacktrace:')[0].strip()}")
                    continue

            if not processed:
                log_success("所有直屬會員已檢查完畢，無需繼續補/扣分。\n")
                all_members_checked = True

        except AdjustmentFailed:
            # 重新拋出 AdjustmentFailed，讓外層處理
            raise
        except StaleElementReferenceException:
            # 重新拋出 StaleElementReferenceException，讓外層處理
            raise
        except Exception as e:
            all_success = False
            error_msg = str(e).split('Stacktrace:')[0].strip()
            log_error(f"發生錯誤: {error_msg}")
            break

    log_success("所有會員任務完成！")
    return all_success

@dataclass
class JfwReturnPlatform:
    key: str = "jfw"
    browser_profile: str = "jfw"
    proxy_profile: str = "jfw"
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
            loading_xpath, loading_xpath2 = login_to_system(driver, username, password)
            close_announcement_popup(driver)
            has_data = navigate_to_players(driver, loading_xpath, loading_xpath2)
            if not has_data:
                self.collector.finish(username, "no_data")
                return
            adjustment_started = True
            completed = process_all_members(driver, target, loading_xpath)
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


def create_platform(platform: str) -> JfwReturnPlatform:
    if platform != "jfw":
        raise ValueError(f"JFW 回分模組不支援平台：{platform}")
    return JfwReturnPlatform()


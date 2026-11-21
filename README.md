# 娛樂城代理帳號管理工具

這是一組以 Python、Selenium 與 Chrome 為基礎的後台自動化工具，用於批次建立會員帳號、取得代理報表，以及調整會員點數。專案依工作類型與平台拆分腳本，並支援多組代理帳號分批執行。

> 請只在已取得授權的帳號與後台環境中使用本工具。網站介面、驗證流程或瀏覽器版本變更，都可能使自動化流程失效。

## 功能與支援平台

| 目錄 | 用途 | 可用腳本 |
| --- | --- | --- |
| `create_account/` | 建立會員帳號，結果輸出到桌面文字檔 | v3 單一入口 `main.py`；在檔案內設定 FIN、PLUS、JFW、JZ 或 WLJ |
| `get_report/` | 擷取上週／本週代理報表並匯出 Excel | v3 單一入口 `main.py`；在檔案內設定 FIN、PLUS、JFW、JZ 或 WLJ |
| `return_points/` | 將會員餘額調整至指定金額 | v3 單一入口 `main.py`；在檔案內設定 FIN、FPD、JFW、JZ 或 WLJ |

三個業務均使用 v3 單一入口與平台模組。

## 環境需求

- Python 3
- Google Chrome
- 可連線至目標後台、代理伺服器及遠端設定來源的網路環境
- Windows 10/11（僅在需要打包 Windows `.exe` 時）

建立虛擬環境並安裝套件：

```bash
python -m venv .venv
```

macOS / Linux：

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell：

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 設定 `用戶資訊.txt`

每個功能目錄都有自己的 `用戶資訊.txt`。直接執行 Python 腳本時，程式會讀取與該腳本位於同一目錄的檔案；使用打包後的程式時，檔案必須放在 `.exe` 旁。

檔案使用逗號分隔，支援空白行及以 `#` 或 `＃` 開頭的註解。建議第一行固定放註解標題，以兼容所有平台腳本。

### 建立帳號

```text
# 帳號,密碼,建立數量,代理
agent001,your-password,5,proxy.example.com:10001:proxy-user
```

### 取得報表

```text
# 帳號,密碼,代理
agent001,your-password,proxy.example.com:10001:proxy-user
```

### 退點／調整點數

```text
# 帳號,密碼,目標金額,代理
agent001,your-password,5000,proxy.example.com:10001:proxy-user
```

代理欄位格式為 `host:port:username`。程式會依代理使用者名稱辨識已設定的供應商；無法辨識的名稱會被判定為格式錯誤。

> 三個 v3 業務的開發環境由各自 `main.py` 的 `USE_PROXY` 控制；`False` 可直連、`True` 必須提供有效 Proxy。Frozen 正式執行檔一律強制使用 Proxy，且 Proxy 失敗不會回退直連。

## 執行方式

從專案根目錄執行對應平台腳本。例如：

```bash
# 建立 FIN 會員帳號
# 先將 create_account/main.py 的 PLATFORM 設為 "fin"
python create_account/main.py

# 取得 JFW 報表
# 先將 get_report/main.py 的 PLATFORM 設為 "jfw"
python get_report/main.py

# 執行 WLJ 點數調整
# 先將 return_points/main.py 的 PLATFORM 設為 "wlj"
python return_points/main.py
```

程式會以每批最多 5 組代理帳號的方式執行，並錯開 Chrome 啟動時間。執行期間請勿手動操作由程式開啟的瀏覽器視窗。

## 輸出檔案

- 建立帳號：在使用者桌面建立 `<代理帳號>.txt`，保存該代理帳號及新建立的會員帳號。
- 取得報表：在使用者桌面建立平台報表，例如 `FIN報表.xlsx`、`JFW報表.xlsx`、`JZ報表.xlsx` 或 `王老吉報表.xlsx`。
- 退點／調整點數：執行結果顯示於終端機，不另建統一報表。

## 打包 Windows 執行檔

每個功能目錄都包含一支 `build.py`。三個 v3 業務均固定打包各自的 `main.py`，並由該檔案的 `PLATFORM` 選擇平台。例如：

```python
PLATFORM = "jfw"
```

可在任意系統先檢查打包指令：

```bash
python create_account/build.py --dry-run
python get_report/build.py --dry-run
python return_points/build.py --dry-run
```

正式產生 Windows `.exe` 必須在 Windows 10/11 執行：

```powershell
python create_account\build.py
python get_report\build.py
python return_points\build.py
```

在 Windows 可直接雙擊對應功能目錄的 `build.py`（例如
`get_report/build.py`）。成功或失敗後視窗都會等待按 Enter，讓你看清楚結果。
如果雙擊後開啟編輯器，請將 `.py` 的預設開啟程式設為 Python，或在命令列執行
`python build.py`。命令列自動化可加 `--no-pause`。

也可以從各功能目錄執行，例如先進入 `get_report` 後執行
`python build.py`。Build 腳本會依自身 `__file__` 定位專案，不依賴目前工作目錄。

產物會放在該功能目錄的 `dist/`。打包前，各功能目錄必須有自己的
`用戶資訊.txt`；打包成功後會將這份檔案原樣複製到 EXE 旁的 `dist/用戶資訊.txt`。

可用參數：

- `--dry-run`：只驗證設定並顯示 PyInstaller 指令。
- `--no-pause`：Windows 執行完成時不等待按鍵。
- `--skip-install`：缺少相依套件時不自動安裝。
- PyInstaller 先在系統 Temp 打包，確認 EXE 已產生後才更新業務目錄的 `dist/`。成功後 `dist/` 只保留本次 `.exe` 與來源 `用戶資訊.txt`；失敗則保留打包前的 `dist/` 狀態，不會新建空的 `dist/`。
- 完整 PyInstaller 輸出會同時顯示在視窗並記錄到系統 Temp 的 `autpslotgame_account_manage_build_logs/<功能目錄名>.txt`；視窗會印出實際路徑。若打包失敗，請查看該檔最後的 `ERROR` 或 Python traceback。
- Build 命令會明確加入倉庫根目錄與 Core／動態平台 hidden imports，確保從任意工作目錄啟動時都能解析 v3 分離式模組。

若功能目錄內提供 `app.ico`，打包時會自動套用圖示。

## 常見問題

### 找不到 `用戶資訊.txt`

確認檔案位於目前執行的主程式旁；若執行的是 `.exe`，則應放在 `.exe` 同一目錄。檔名必須完全一致。

### Chrome 無法啟動或版本不相容

先更新本機 Chrome，再重新安裝 `requirements.txt` 中的套件。專案會嘗試偵測 Chrome 主版本並建立對應的 WebDriver。

### 登入、驗證碼或頁面元素失敗

JZ 流程包含 OCR 驗證碼辨識，辨識可能因圖片樣式改變而失敗。其他平台若更新後台版面，也可能需要同步調整 Selenium 定位條件。

### 報表或文字檔沒有出現

先查看終端機中的錯誤訊息，再確認桌面目錄是否存在且可寫入。部分流程只有在成功取得資料後才會產生檔案。

## 資安注意事項

- `用戶資訊.txt`、`account.md`、桌面輸出檔及 `dist/用戶資訊.txt` 都可能含有明文帳號或密碼；`用戶資訊.txt` 已不受 `.gitignore` 排除，提交前請確認內容與版本庫存取權限。
- 建議使用測試帳號開發，並限制帳號權限及代理來源。
- 分享日誌或錯誤畫面前，先遮蔽帳號、密碼、代理位置及會員資料。
- 若真實憑證曾進入版本控制，僅刪除檔案並不足夠；請立即輪替憑證，並依團隊流程清理版本歷史。


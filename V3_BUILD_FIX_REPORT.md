# autpslotgame_account_manage v3.0 Windows Build 修復與驗收報告

日期：2026-10-28

> 後續需求已改為直接打包各功能目錄的 `用戶資訊.txt`，並移除
> `用戶資訊.example.txt` 與對 `用戶資訊.txt` 的 Git 忽略規則。
> 下文關於安全模板的描述是當時的歷史驗收紀錄；目前行為請以 README 為準。

本機驗證環境：macOS 15.7.1 arm64、Python 3.9.6

Windows EXE 驗證環境：未提供

## 狀態定義

- **PASS**：已在目前環境實際執行並通過。
- **FAIL**：已實際執行且失敗。
- **STATIC VERIFIED**：已由原始碼、命令內容或靜態測試確認，但未在 Windows EXE 實機執行。
- **NOT TESTED**：目前環境無法執行。

## 1. Windows 錯誤的實際根本原因

**根本原因已確認。** `core.build` 在開發機工作目錄中實際存在於
`core/build/`，但 `.gitignore` 的 `**/build/` 規則把它當成 PyInstaller
暫存目錄忽略。`core/build/__init__.py` 與 `core/build/settings.py` 因此沒有被 Git
追蹤，也不會出現在 Windows clone／下載的專案中。

三個 `build.py` 都會執行：

```python
from core.build import BuildSettingsError, read_main_settings
```

macOS 原開發目錄因仍保留被忽略的本機檔案而可正常匯入；Windows 取得的版本沒有
`core.build` 套件，所以發生：

```text
ModuleNotFoundError: No module named 'core.build'
```

專案根路徑插入邏輯原本已存在且方向正確；本次錯誤不是 `__init__.py` 語法、假的
同名套件或 `BuildSettingsError`／`read_main_settings` 未實作，而是必要原始碼被忽略。

## 2. 發現的 Build 問題與修正

| 狀態 | 問題 | 修正 |
| --- | --- | --- |
| PASS | `core/build/` 被 `**/build/` 忽略 | `.gitignore` 明確加入 `!core/build/` 與 `!core/build/*.py`，讓 Core Build 原始碼進入版本控制 |
| PASS | 三個 Builder 重複維護依賴、PyInstaller 命令、清理與交付邏輯 | 新增 `core/build/packaging.py` 作為單一共用實作；三個業務只保留平台與名稱設定 |
| STATIC VERIFIED | PyInstaller 從業務目錄分析 `main.py` 時，未明確加入倉庫根目錄 | 所有命令新增絕對路徑 `--paths=<repository-root>` |
| STATIC VERIFIED | Hidden imports 只有平台與第三方模組，未完整明列 Core、actions、input schema 與平台 registry | 新增 Core 共用 hidden imports，三個業務分別加入 package、actions、input_schema、platforms 與全部動態平台模組 |
| PASS | Build 依賴被三份腳本重複宣告，容易漂移 | `REQUIRED_PACKAGES`、`COLLECT_ALL`、`COPY_METADATA` 集中至 Core |
| PASS | 舊依賴檢查只確認模組可匯入，錯誤版本也會被當成可用 | 同時檢查 distribution 版本；缺少或版本不符才安裝鎖定版本，`--skip-install` 則明確失敗 |
| PASS | 乾淨 clone 不含被忽略的真實 `用戶資訊.txt`，舊 Builder 因要求該檔而無法開始 | Build 驗證改用已追蹤的各業務 `用戶資訊.example.txt` |
| PASS | 舊 Builder 會把開發機真實 `用戶資訊.txt` 複製進 `dist/` | 成功後只用 example 建立 `dist/用戶資訊.txt`；測試證實真實帳密不會被複製 |
| PASS | Build 暫存與 Python cache 會留在業務目錄，失敗時容易被誤認成交付產物 | PyInstaller 暫存改放系統 Temp；成功後 `dist/` 只保留本次 EXE 與安全模板，失敗時清除所有暫存與不完整產物 |
| PASS | 文件只示範一個正式 Build 命令，且描述會複製真實客戶檔案 | README 補上三個 Builder、任意工作目錄與安全模板行為 |

未發現需要修改 XPath、Selenium 操作、報表計算、建立帳號或回分邏輯的 Build
阻礙；本次沒有為打包修改上述業務流程。

## 3. 實際修改檔案

- `.gitignore`
- `core/build/__init__.py`（原本只存在於被忽略的本機目錄，現在納入版本控制）
- `core/build/settings.py`（原本只存在於被忽略的本機目錄，現在納入版本控制）
- `core/build/packaging.py`（新增）
- `create_account/build.py`
- `get_report/build.py`
- `return_points/build.py`
- `tests/test_build_settings.py`
- `README.md`
- `V3_BUILD_FIX_REPORT.md`

## 4. 修改前後行為差異

### 修改前

- 開發機因殘留 ignored `core/build` 而可執行，乾淨 Windows 專案則缺少模組。
- PyInstaller 命令沒有明確 `--paths=<repository-root>`。
- Core 與業務支援模組主要依賴 PyInstaller 自動推斷。
- 三份 Build 共用邏輯完全複製。
- Build 必須先存在真實 `用戶資訊.txt`，並把該檔複製到交付目錄。
- Build 暫存與 `__pycache__` 會出現在業務目錄中。

### 修改後

- `core.build` 是正式、可追蹤的套件。
- 三個 Builder 從專案根目錄、業務子目錄或其他目前工作目錄啟動時，都依
  `__file__` 定位同一個倉庫根目錄。
- PyInstaller 明確取得倉庫 root、Core、schema/actions 與所有動態平台模組。
- EXE 名稱、平台選擇、onefile/console 模式、`dist/` 位置及操作參數保持不變。
- 交付 `用戶資訊.txt` 由安全 example 產生，不帶入開發機客戶資料；三個業務的
  example 格式仍各自獨立，未被統一。
- PyInstaller 暫存改放在系統 Temp，業務目錄不再留下 `build/`；Python cache 也會清除。
- 每次 Build 都從乾淨輸出開始；成功後 `dist/` 僅留下本次 EXE 與安全模板，失敗時
  清除暫存與不完整產物，並在終端機指出應查看 PyInstaller 的第一個錯誤。

## 5. 三大業務 Build 狀態

| 業務 | `--dry-run`（根目錄） | `--dry-run`（業務目錄） | 任意 cwd | Windows 正式 Build |
| --- | --- | --- | --- | --- |
| `create_account` | PASS | PASS | PASS | NOT TESTED |
| `get_report` | PASS | PASS | PASS | NOT TESTED |
| `return_points` | PASS | PASS | PASS | NOT TESTED |

目前平台設定均為 JFW，因此 dry-run 實際驗證的輸出名稱為 `JFW創角`、`JFW報表`、
`JFW回分`。所有平台 target 名稱與 hidden imports 均由測試檢查；各平台 Windows EXE
仍須逐一在 Windows 改 `PLATFORM` 後建置。

## 6. Core、平台模組與依賴驗證

| 狀態 | 驗證 |
| --- | --- |
| PASS | Python 3.9.6 可匯入 `core.build`、三個 Build 模組與共用 packaging 模組 |
| PASS | `create_account`、`get_report`、`return_points` 的所有 registry 平台均已實際動態載入 |
| PASS | Build 命令包含 `core.build.settings`、input、logger、proxy、uc、workers |
| PASS | Build 命令包含各業務 actions、input_schema、platform registry 與全部平台模組 |
| STATIC VERIFIED | `requirements.txt` 與共用 Build 依賴涵蓋 Selenium、UC、Excel、BeautifulSoup/lxml、pandas、OCR、ONNX、Pillow、NumPy、requests 與 PyInstaller |
| STATIC VERIFIED | ddddocr、onnxruntime、Pillow、OpenCV 等需要資料／二進位內容的套件使用 `--collect-all`；使用到的 distribution metadata 使用 `--copy-metadata` |

PyInstaller 在本機未安裝，且 PyInstaller 不能跨平台產生 Windows EXE，因此本次沒有
產生 macOS 假冒的 Windows 產物，也沒有宣稱 hidden-import 分析已經過 Windows
PyInstaller 實際封裝。

## 7. 正式版 Proxy 安全驗證

狀態：**STATIC VERIFIED**（原始碼）＋ **PASS**（本機單元測試）。

- 三個 `main.py` 都透過 `effective_use_proxy()` 決定執行模式。
- `sys.frozen=True` 時一律回傳 `True`，不受 source 版 `USE_PROXY=False` 影響。
- frozen EXE 的 `用戶資訊.txt` 固定從 `sys.executable` 所在目錄讀取。
- `use_proxy=True` 時，輸入 parser 要求 Proxy 欄位存在且必須通過 parser。
- Worker 在缺少 Proxy 時直接失敗。
- Proxy start、認證或連線失敗會停止該 Worker。
- Worker 沒有 Proxy 失敗後以 `proxy_url=None` 重啟瀏覽器的分支。
- 外部 TXT 只能提供資料，不能改變 frozen Proxy 強制政策。

Build／Input／Proxy／Worker／Browser 專項共 62 項測試已實際通過。

Windows frozen EXE 的真實 Proxy 失敗行為仍為 **NOT TESTED**，必須用無效測試資料在
Windows 執行確認，不得使用正式客戶帳號。

## 8. 用戶資訊與輸出路徑

| 狀態 | 項目 |
| --- | --- |
| PASS | 三個 `用戶資訊.example.txt` 維持各自欄位格式 |
| PASS | finalize 測試證實只複製安全模板、不會複製旁邊的真實測試憑證，且 `dist/` 僅保留本次 EXE 與模板 |
| PASS | frozen input 路徑解析測試確認為 EXE 同目錄的 `用戶資訊.txt` |
| STATIC VERIFIED | 中文檔名由 `pathlib`／Python 檔案 API 處理，沒有 shell 字串拼接 |
| STATIC VERIFIED | 既有各平台 UTF-8／UTF-8-SIG policy 未修改 |
| STATIC VERIFIED | Excel 與建立帳號輸出仍使用使用者桌面／既有 fallback，沒有改為 `_MEIPASS` |

## 9. 實際測試結果

### PASS

```text
python3 -m unittest tests.test_build_settings
Ran 9 tests ... OK

python3 -m unittest tests.test_build_settings tests.test_input tests.test_proxy \
  tests.test_workers tests.test_browser tests.test_import_safety
Ran 62 tests ... OK
```

三個根目錄 dry-run、三個業務目錄 dry-run，以及測試內的任意 cwd dry-run 均為
exit code 0。

### FAIL（既有業務測試，未依本任務修改）

完整套件：

```text
python3 -m unittest discover -s tests
Ran 141 tests ... FAILED (failures=2)
```

失敗項目：

1. `test_jfw_excel_keeps_period_split_columns_and_filename`：目前 JFW 匯出未在測試期待的
   玩家退水總計欄寫入 `4.00`。
2. `test_every_migrated_xpath_matches_v2_snapshot`：目前 JFW 回分
   `navigate_to_players` 的 XPath 與 v2 snapshot 不一致。

兩項均屬報表計算／XPath 業務範圍，與本次 Build 修改無關；任務明確禁止更改，因此
保留並如實記錄。

## 10. Windows EXE 驗收結果

| 項目 | 狀態 | 原因 |
| --- | --- | --- |
| Windows PyInstaller 正式 Build | NOT TESTED | 目前為 macOS，且本機沒有 PyInstaller |
| `.exe` 實際產生與檔名 | NOT TESTED | 必須在 Windows 建置 |
| `.exe` 啟動／ModuleNotFoundError | NOT TESTED | 沒有 Windows 產物 |
| EXE 旁 TXT 讀取 | STATIC VERIFIED | 路徑函式與單元測試通過，尚未在 EXE 實測 |
| Frozen Proxy 強制 | STATIC VERIFIED | 程式與單元測試通過，尚未在 EXE 實測 |
| Chrome／UC 啟動 | NOT TESTED | 需要 Windows、Chrome 與 EXE |

## 11. Windows 可直接執行的驗收指令

以下 PowerShell 指令應在乾淨 clone、Python 3.9、Windows 10/11 執行：

```powershell
cd C:\Users\user\Desktop\autoslotgame_account_manage-main

py -3.9 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Build 與 Proxy／輸入靜態及單元驗證
python -m unittest tests.test_build_settings tests.test_input tests.test_proxy tests.test_workers tests.test_browser tests.test_import_safety

# 三個 Builder 先做不產生檔案的檢查
python create_account\build.py --dry-run
python get_report\build.py --dry-run
python return_points\build.py --dry-run

# 正式 Build（先在各 main.py 將 PLATFORM 設成要交付的平台）
python create_account\build.py
python get_report\build.py
python return_points\build.py

# 確認各 dist 只含本次 EXE 與安全模板
Get-ChildItem create_account\dist
Get-ChildItem get_report\dist
Get-ChildItem return_points\dist
```

每個業務應逐一切換其支援平台並重跑 Build：

- create_account：`fin`、`plus`、`jfw`、`jz`、`wlj`
- get_report：`fin`、`plus`、`jfw`、`jz`、`wlj`
- return_points：`fin`、`fpd`、`jfw`、`jz`、`wlj`

安全啟動驗收：保留 Build 產生的假資料模板，不填正式帳密，直接啟動 EXE。預期程式
因沒有有效 Proxy／有效帳號資料而停止，不得開啟直連 Chrome。再使用專用、無權限的
測試帳號與故意失敗的測試 Proxy 驗證認證／連線失敗會停止該帳號。禁止使用正式會員
或執行真實創帳、回分。

## 12. 未來維護注意事項

1. 不可刪除 `.gitignore` 對 `core/build` 的反向規則；業務 `build/` 仍是暫存目錄。
2. 新增 Core 子模組、動態平台或第三方套件時，同步更新
   `core/build/packaging.py` 與 Build 測試。
3. 不要把真實 `用戶資訊.txt`、帳密、Proxy 或桌面輸出加入 hidden imports／datas。
4. Windows EXE 必須在 Windows 以目標 Python 版本建置，不能跨平台宣稱通過。
5. 正式版不得改成以 `USE_PROXY` 直接決定 frozen 行為；必須保留
   `effective_use_proxy(..., is_frozen=True) == True`。
6. 交付前應檢查 `dist/用戶資訊.txt` 仍是安全模板；填入正式資料後不得回存版本庫。
7. 若 PyInstaller 更新，應重新驗證 UC、Chrome、ddddocr、onnxruntime 與平台動態 import。

# DRM_Revision

DRM_Revision 管理每個 Project 的多次 DRM 改版。**匯入一份新的 CPreport 或 JSON 異動檔，系統就會建立一筆 Revision。** 每筆 Revision 保存原檔、Rule 異動和工具配置，每個 EDA 工具各自記錄到期日、Owner、判定與 Review。

**Step 6 已提供工作表即時儲存。** 可在網頁編輯 Owner、Status、QA、Review 與 Note，並查閱單條 Rule 的修改紀錄。[工作表操作](#編輯-rule-工作表)說明儲存時機及衝突處理。尚無登入及權限控管，限受控測試環境使用合成或去識別化資料。

## 設定 Node 與 EDA 工具

**新工作區沒有預建 Node。** 真實名稱只放在受保護的部署設定、資料庫和公司內部資料中。請勿提交正式設定檔、報告、備份或含正式名稱的截圖。範例、測試和文件均使用虛構名稱。

1. 在私人 `config.yml` 的 `eda_tools` 清單新增工具。每個工具需有固定的 `code` 和顯示用的 `name`。既有環境升級時請沿用資料庫中的工具代碼，以保留原有關聯。
2. 重啟後，進入右上角的「設定」，按「新增 Node」，輸入名稱、啟用適用的工具並決定是否允許 2nd owner。
3. 按「儲存變更」。工作表只顯示匯入時存在且目前在該 Node 啟用的工具。停用工具後，既有 Revision 會隱藏該工具的欄位、到期日和篩選選項。重新啟用後會恢復原有資料。其他已開啟的分頁需重新整理。
4. 每個 Revision 保留匯入時的工具名稱、期限與 2nd owner 設定。新增工具只套用到之後匯入的 Revision。

詳見 [外部設定與升級](docs/DEPLOYMENT.md#eda-工具清單) 及 [config.example.yml](config.example.yml)。

## 啟動

既有工作區升級至 `rev_0004` 前，請停止服務、備份資料庫，依[升級步驟](docs/DEPLOYMENT.md#既有資料庫升級)執行 `make migrate` 和 `make check-db`。**升級會刪除 Comment，保留 Note 的內容與版號。** 已保存的 CPreport 和 JSON 會在首次預覽時自動建立行號索引，無須重傳。已完成升級的環境，在專案根目錄執行以下指令。

```sh
make run
```

服務使用 `config.yml` 的 `database.name`，範例為 `drm_revision_workspace`。若先前用 `TARGET_DB` 選擇工作區，請將該庫名填入設定檔。既有 Revision、原檔與工作均可沿用，無須重新匯入。服務會檢查結構，遇到其他系統的資料表會停止啟動。

開啟終端或 `logs/drm.log` 的 `Serving on` 網址。若省略最外層 `port`，系統會分配可用埠號。啟用 `traefik-api.enable` 後，服務會自動註冊設定的路由。使用共用 Traefik 時請指定專用的 `base_path`。若回傳 409，請先核對同名路由是否已有服務運作，詳見[自動註冊路由](docs/DEPLOYMENT.md#自動註冊路由)。

### 首次安裝

準備 Python 3.9、建置用 Node.js 和 npm、公司提供的 MariaDB。首次安裝且尚無設定檔時，複製 [config.example.yml](config.example.yml) 為 `config.yml`，執行 `chmod 600 config.yml` 並填入本機連線設定。MariaDB 預設位址為 `127.0.0.1:3306`。帳密與 token 請勿提交。

**要搬移舊版 SQLite 資料時，設定完成後請直接依照 [Legacy SQLite 遷移至 MariaDB](#legacy-sqlite-遷移至-mariadb) 操作。** 以下三行適用於建立全新的空白工作區。

```sh
make init-db
make check-db
make run
```

`make init-db` 建庫並套用 Alembic。若 DBA 已建空庫，第一行可改為 `make migrate`。部署更新前先備份，再依序執行 `make migrate` 與 `make check-db`。實際啟動只做結構檢查與空庫初始配置。

## 試用兩次改版

以下示範在隔離環境使用範例設定檔。請先在[「設定」](docs/REVISION_WORKSPACE.md#node-與工具設定)新增虛構的 Node `Alpha`，開啟兩種範例工具並儲存。

網頁和腳本各只傳送一次原檔。服務預設不限制檔案大小。舊設定檔若仍有 `upload_limit_bytes: 5242880`，請改為 `upload_limit_bytes: null` 或移除該欄，再重新啟動。請確認 [暫存空間及代理設定](docs/DEPLOYMENT.md#大檔匯入)。

1. 點「匯入 CPreport / JSON」，選 Alpha，在 Project 欄位輸入新名稱，填寫 Tool One／Tool Two 到期日。選取 [DRM.Diff.CPreport](samples/DRM.Diff.CPreport) 後按一次「匯入」，系統會一起建立 Project 和第一筆 Revision，包含 6 筆異動。
2. 再按側欄同一個匯入按鈕，沿用帶入的 Project，填寫到期日並匯入 [DRM.Next.CPreport](samples/DRM.Next.CPreport)。第二版共 3 筆。重送完全相同的檔案可開啟原版本。
3. 用側欄或 Revision 選單切換版本，點 M3.L.0.T 可在 Inline 與 Split 間切換。點右上角檔名可[連續捲動原始報表](docs/REVISION_WORKSPACE.md#預覽與下載原檔)、拖曳至檔尾，或輸入行號按 Enter 跳轉。按「下載原檔」才會下載完整檔案。

![DRM 改版工作區](docs/images/revision-workspace.png)

## 編輯 Rule 工作表

升級 Step 6 時，在專案根目錄重新執行 `make run` 建置前端並啟動新版後端。若原服務仍在執行，先停止舊程序。沿用已升級至 `rev_0004` 的工作區，無須重建資料庫或重新匯入。

1. 開啟 Project，選擇 Revision。工作表預設唯讀，可搜尋、篩選、檢視 Rule 差異、Note 全文與修改紀錄。
2. 選好 EDA 工具，按工作表右上方的「編輯」後即可修改。Owner 目前手動輸入，每次有效變更即時儲存，使用輸入法時等組字完成才送出。選擇 Status、勾選 QA 或 Review 時立即送出。每位 Owner 有獨立的判定與 QA，每種工具只有一份 Review。
3. 支援 2nd Owner 的工具會顯示「待確認」。逐條選擇「不需要」或「需要 2nd Owner」。**一旦建立 2nd 工作，目前會保留這個位置。** 可以清空姓名或改指派其他人。
4. 工作表右側顯示各工具共用的 Note 預覽。點選文字或「新增 Note」開啟全文。**關閉 Note 視窗時才儲存**，新增、修改或清空都只記錄最後的內容。若未修改或已改回原文，不會新增紀錄。點選旁邊的時鐘圖示可查閱該條 Rule 的修改紀錄。
5. 工作表底部顯示「已儲存」後，按「結束編輯」可回到唯讀，已寫入的變更會保留。切換 Project、Revision、EDA 工具或重新整理頁面也會回到唯讀。
6. 若斷線，請保留分頁，恢復連線後按「重試」。同欄衝突時先核對雙方內容，再選「採用資料庫版本」或「重新送出我的值」。重送仍會核對版號。

草稿僅保留在目前分頁，強制關閉可能遺失未提交的內容。已封存的版本只供查閱。詳見[工作表規則](docs/REVISION_WORKSPACE.md#分工具編輯)與[並行測試方式](docs/TESTING.md#即時儲存與並行寫入)。

## 匯入 JSON

用同一個「匯入 CPreport / JSON」按鈕選取 [DRM.Reports.json](samples/DRM.Reports.json)。這份範例會建立一筆 Revision，包含 5 條 CPreport 路徑和 4 筆異動。系統直接使用 JSON 的 `rules`，略過 `SAME`。路徑只供查閱，無須另外上傳或掛載報表。詳見[格式說明與畫面](docs/REVISION_WORKSPACE.md#json-v1)。

## Legacy SQLite 遷移至 MariaDB

在專案根目錄執行以下步驟。`make legacy-import` 會唯讀開啟舊版 SQLite 複本，將資料寫入獨立的 MariaDB 候選庫。範例使用 `drm_migration`。匯入涵蓋整份複本，不會合併至現有工作區或自動切換服務。

### 1. 準備舊版資料

- 使用 SQLite 備份功能取得一致的離線複本。將下方的 `/path/to/legacy.sqlite` 換成複本的實際路徑。若複本旁還有同名的 `-wal` 或 `-journal`，請重新取得完整備份，切勿直接刪除日誌。
- 遷移程式會檢查完整性，並核對交接版本的四張表 `node`、`project`、`revision`、`rule`、欄位名稱、宣告型別與主鍵。若結構有差異，請先比對 [Legacy 欄位對照](docs/FIELD_MAPPING.md)。
- 需要保留原始 CPreport 時，請另外準備原檔目錄。SQLite 中的檔名無法還原檔案內容。備份、附件與對帳報告請保存在公司內部受控位置，勿提交至 Git。

先執行交接第 8 項的唯讀檢查。這一步無須設定檔或 MariaDB，備妥相依套件後即可離線執行。指定 `REPORTS_DIR` 會另核對原檔清冊。省略它代表未查附件。

```sh
make legacy-check SOURCE=/path/to/legacy.sqlite
```

查看終端列出的 `storage/migration-reports/legacy-check-*.json`。請確認來源的 `snapshot_digest`、四表筆數、觸發器差異、缺上層資料、空版與舊進度差額。報告欄位見[交接第 8 項](docs/MIGRATION.md#交接第-8-項)。

| `status` | 處理方式 |
| --- | --- |
| `ok` | 已通過離線檢查，可準備獨立候選庫。 |
| `review` | 已完成檢查，請核對差異。合成複本刻意省略舊觸發器，會得到這個結果。 |
| `blocked` | 指令失敗。先處理複本完整性或結構差異，再重新檢查。 |

### 2. 設定 MariaDB 與歷史工作的 EDA 工具

在私人 `config.yml` 確認 `database` 的主機、連接埠與帳密。`database.name` 保留平常使用的工作區名稱，**必須與 `TARGET_DB` 不同**。若使用其他設定檔，每個 `make` 指令都要加上相同的 `CONFIG=/path/to/config.yml`。

將 `legacy_tool_code` 設為 `eda_tools` 清單中對應舊系統的 `code`。以下為設定片段，既有環境請沿用現有工具代碼。

```yaml
eda_tools:
  - code: tool_one
    name: Tool One
legacy_tool_code: tool_one
legacy_node_aliases: {}
```

所有歷史工作都會歸到這一個工具。若舊資料來自多個工具，請先確認歸屬規則。只有需要合併已確認的 Node 別名時，才在 `legacy_node_aliases` 填入舊名稱到標準名稱的對照。

### 3. 建立並檢查候選庫

```sh
make init-db TARGET_DB=drm_migration
make check-db TARGET_DB=drm_migration
```

若 DBA 已建立空庫，第一行改用 `make migrate TARGET_DB=drm_migration` 建立資料表。**此時先不要執行 `make run TARGET_DB=drm_migration`**，服務啟動會寫入初始資料，導致首次匯入被拒絕。

### 4. 匯入 SQLite 複本

下列兩種方式擇一。僅匯入 SQLite 時，請明確指定 `SOURCE`。省略時 Makefile 會讀取範例路徑 `storage/legacy-sample.sqlite`。

```sh
make legacy-import TARGET_DB=drm_migration SOURCE=/path/to/legacy.sqlite
```

若要一併匯入原檔或指定舊資料時區，請從第一次匯入就改用下列指令，並在步驟 5 沿用相同參數。

```sh
make legacy-import TARGET_DB=drm_migration SOURCE=/path/to/legacy.sqlite REPORTS_DIR=/path/to/reports SOURCE_ZONE=Asia/Taipei
```

- `REPORTS_DIR` 對應 CLI 的 `--reports-dir`，指向存放舊 CPreport 原檔的目錄，依檔名配對。缺檔或無法唯一對應時會列入對帳報告。沒有原檔時省略此參數。
- `SOURCE_ZONE` 對應 `--source-zone`，僅在已確認舊資料時區時指定。時區不明時省略，系統會保留未帶時區的原值並標記待確認。
- `REPORT_DIR` 對應 `--report-dir`，指定檢查及對帳 JSON 的輸出目錄，請與原檔目錄分開。

### 5. 核對結果與重跑

在開啟候選庫工作區前，用同一份複本執行唯讀對帳。若步驟 4 有指定附件或時區，請在下列指令加上相同的 `REPORTS_DIR` 或 `SOURCE_ZONE`。

```sh
make legacy-verify TARGET_DB=drm_migration SOURCE=/path/to/legacy.sqlite
```

此指令只接受已完成的批次。空庫、失敗或中斷的批次都會停止，不會開始匯入或續跑。終端會列出新增、略過、隔離筆數和對帳 JSON 路徑。匯入及唯讀對帳報告預設寫入 `<storage_dir>/migration-reports/`。

1. 在 `counts` 逐表確認 `source = mapped + isolated + excluded`。檢查 `isolated` 的來源 ID 與 `issues` 警告，確認哪些資料尚未轉入工作區。
2. 比對 `target_counts`、`revisions` 的逐版筆數及 `attachments_verified` 的原檔核對數。匯入指令成功仍可能有隔離資料或附件缺漏。
3. 比對離線檢查、匯入及唯讀對帳報告的 `snapshot_digest`。後兩份的 `run_id`、`plan_digest`、筆數及例外應一致，唯讀對帳應顯示 `verify_only=true`、`added=0`。

匯入按 Revision 分批提交。若中途失敗，已提交的版本會保留。有有效檢查點時可用相同指令續跑。若檢查點無效、來源或轉換設定改變，或目標資料已被修改，請保留原庫與報告，另建空庫從步驟 3 重新執行。

### 6. 開啟工作區驗收

```sh
make run TARGET_DB=drm_migration
```

開啟終端顯示的 `Serving on` 網址，從側欄抽查 Node、Project、不同 Revision 的 Rule 描述與原檔。若原服務仍在執行，請為驗收服務使用獨立設定檔，停用 `traefik-api.enable` 並使用不同的埠號或省略 `port`。

**未封存的 Legacy Revision 也能按「編輯」進行修改。** 更新前端與後端即可沿用既有工作區，無須重新匯入。請在首次編輯前完成 `legacy-verify` 並備份。工作表會自動儲存，寫入後再用原複本對帳會偵測到目標內容變動。

`TARGET_DB` 只套用於本次指令。完成對帳、備份及[上線前核對](docs/MIGRATION.md)後，若決定採用候選庫，再將服務設定檔的 `database.name` 改為驗收通過的庫名，重新啟動服務。請保留原工作區與 SQLite 備份供回查。

## 開發指令

| 指令 | 用途 |
| --- | --- |
| `make run` | 建置 React 前端，由 FastAPI 提供工作區與 API |
| `make init-db`、`make migrate`、`make check-db` | 建庫並套用遷移、升級、核對結構 |
| `make backend`、`make frontend` | 安裝鎖版後端依賴，或安裝前端依賴並建置 |
| `make test`、`make test-backend`、`make test-frontend` | 全套、pytest、Chrome 測試 |
| `make lint` | Ruff、ESLint、TypeScript |
| `make` 或 `make executable` | 建立包含網頁和遷移的單檔 `backend/dist/DRM_Revision` |
| `make package-backend` | 使用既有前端產物重新打包 |
| `make legacy-sample` | 建立合成 SQLite 複本供[遷移演練](docs/REVISION_WORKSPACE.md#legacy-試跑)，已有舊版複本時可跳過 |
| `make legacy-check SOURCE=/path/to/legacy.sqlite` | 唯讀檢查 SQLite 複本，列出結構及資料差異 |
| `make legacy-import TARGET_DB=drm_migration SOURCE=/path/to/legacy.sqlite` | [將 Legacy SQLite 遷移至 MariaDB](#legacy-sqlite-遷移至-mariadb) 並產生對帳報告 |
| `make legacy-verify TARGET_DB=drm_migration SOURCE=/path/to/legacy.sqlite` | 唯讀核對已完成的候選庫與 SQLite 複本 |
| `make clean` | 清理前端建置及單檔打包產物，保留依賴與資料庫 |

可指定 `PYTHON=/path/to/python3.9`、`NPM=/path/to/npm`、`CONFIG=/path/to/config.yml`。正式目標為 RHEL 8.10 x86_64、Python 3.9.10 與 MariaDB 10.2.34。Binary 執行時不需要 Node.js 或外部網路。

## 文件

- [開發計畫與進度](docs/PLAN.md) · [交接需求對照](docs/HANDOFF_REVIEW.md)
- [操作、腳本、API 與程式目錄](docs/REVISION_WORKSPACE.md) · [測試與驗收](docs/TESTING.md)
- [建置、離線部署與 tcsh](docs/DEPLOYMENT.md)
- [資料模型](docs/DATA_MODEL.md) · [MariaDB 資料字典](docs/DATABASE_SCHEMA.md)
- [Legacy 欄位對照](docs/FIELD_MAPPING.md) · [遷移及對帳](docs/MIGRATION.md)

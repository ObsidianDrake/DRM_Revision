# DRM_Revision 測試與驗收

從專案根目錄執行。請備妥 Chrome、Python 和 npm 建置環境。所有驗收以 [開發計畫](PLAN.md) 及 [交接需求](HANDOFF_REVIEW.md) 為準。

```sh
make lint
make test
```

`make test` 執行 pytest、前端建置與 Playwright。預設測試在暫存目錄使用 SQLite 替身，不讀取本機的工作區資料。Chrome 測試啟動獨立 FastAPI，使用 `http://127.0.0.1:18927/qa/drm/`，結束後會關閉。預設略過 MariaDB 競寫、百人模擬及外部 Traefik-API 專案的整合測試。

## 實際 MariaDB 與 Traefik-API

以下指令取用指定設定檔的 MariaDB 連線。請選用測試伺服器，帳號需能建立及刪除測試庫。每個整合案例使用自己的 `drm_scratch_*` 隨機庫，測試結束只移除該案建立的庫。Traefik-API 使用指定專案的 `venv/bin/python`、本機動態埠與暫存路由目錄，不會送出正式的路由註冊。

```sh
env REVISION_DB_TEST_CONFIG=config.yml DRM_TEST_ROUTE_API=../Traefik-API make test-backend
```

要檢查打包執行檔的啟動行為，請先建置後執行以下指令。

```sh
make executable
env REVISION_DB_TEST_CONFIG=config.yml DRM_TEST_BINARY=backend/dist/DRM_Revision .venv/bin/python -m pytest -q backend/tests/integration/test_startup.py
```

## 大型報表預覽

[大型原檔測試](../frontend/tests/large-preview.spec.ts)預設使用 2 MiB 合成 CPreport。以下指令將該案例改用 100 MiB，並執行[預覽操作測試](../frontend/tests/report-preview.spec.ts)。請先確認測試機有足夠空間可存放上傳檔、暫存檔及資料庫複本。

```sh
make frontend
cd frontend
env REVISION_DB_TEST_CONFIG=config.yml DRM_TEST_LARGE_PREVIEW=1 npm test -- large-preview.spec.ts report-preview.spec.ts
```

檔案由 3 條範例 Rule 和重複分隔線組成。測試上傳後直接將捲軸拖到檔尾，再跳到五個不連續的行號並返回開頭，檢查可見行、DOM 中的列數及請求數量。另測跨批捲動、百萬行密集換行、超長單行、自動換行後定位、延遲回應取消、回應大小限制、失敗重試與下載一致性。

[索引測試](../backend/tests/integration/test_indexed_preview.py)會將隔離庫分別退回 rev_0001 整檔與 rev_0002 分塊格式，升級後同時發出兩個預覽請求。驗證首次補建、後續重用、失敗回滾、原檔逐位元組比對，以及工作紀錄和 Legacy 對帳指紋保持一致。正式資料庫直接升級，無需降版或重新匯入。

2026-12-30 以 Chromium 和隔離 MariaDB 11.8.9 實測 100 MiB 合成檔。從開啟到顯示最後一行共 2 次預覽請求，完成五次跳轉並返回開頭共 13 次。這些數字只計算預覽請求，不包含上傳、工作表查詢或舊檔首次建立索引的資料庫讀取。測試也會記錄垃圾回收後的 JavaScript 堆積記憶體，無法代表瀏覽器總記憶體或峰值。

## 即時儲存與並行寫入

在可建立測試庫的本機 MariaDB 執行以下兩項驗證。瀏覽器測試會使用範例工具和合成資料，僅取用設定檔的資料庫連線資訊。設定檔路徑可從專案根目錄指定。

```sh
env REVISION_DB_TEST_CONFIG=config.yml DRM_TEST_CONCURRENCY=1 .venv/bin/python -m pytest -s -q backend/tests/integration/test_autosave.py
env REVISION_DB_TEST_CONFIG=config.yml make test-frontend
```

- 第一行驗證兩次改版、同筆 Note 的首次競寫與後續更新，並啟動 100 個合成編輯者。每輪 80 人各改獨立欄位，另 20 人持相同版號競寫同一欄。三輪共 300 次 PATCH，預期 243 次成功及 57 次 HTTP 409，逐一比對衝突內容、最終值與稽核紀錄。任何其他結果都會使測試失敗。
- 第二行使用獨立測試服務，整批 Playwright 測試共用一個隨機暫存庫。正常結束時以 SIGINT 停止服務並清理該庫。請避免強制終止測試程序。未指定 `REVISION_DB_TEST_CONFIG` 時沿用 SQLite 替身。
- 並行測試的 p95 是本機 FastAPI TestClient 呼叫耗時的第 95 百分位，包含後端排隊及資料庫寫入。公司內仍需測量實際網路及代理延遲、連線池等待、鎖定、批次操作及持續負載。瀏覽器組字使用 Chrome DevTools Protocol，實際中日文輸入法另在公司 Windows Chrome 驗收。

## 驗收範圍

| 測試位置 | 核對內容 |
| --- | --- |
| [單元測試](../backend/tests/unit/) | 設定檔、埠號、CLI 目標、遷移隔離、文字報告格式與行號 |
| [啟動測試](../backend/tests/integration/test_startup.py) | 自動及固定埠、子路徑、路由衝突、工作區 API、註冊失敗釋放埠號 |
| [API 測試](../backend/tests/integration/test_api.py) | 單次提交、兩次改版、重送、空版、節錄、跨專案隔離、14,677 筆分頁、版本衝突與交易回滾 |
| [大檔匯入](../backend/tests/integration/test_large_import.py)、[腳本](../backend/tests/integration/test_startup.py) | 預設無大小限制、分塊回讀與完整性、移除預覽端點、舊檔升級、管理員選設上限、命令列單次上傳 |
| [JSON v1 解析](../backend/tests/unit/test_json_report.py)、[匯入交易](../backend/tests/integration/test_json_report.py)、[Chrome](../frontend/tests/report-json.spec.ts) | 路徑原樣保存、報表無須存在、三類異動、SAME 排除、空版、錯誤定位、原檔下載、重新整理及原文對照 |
| [EDA 工具](../backend/tests/integration/test_tool_config.py)、[首次設定](../frontend/tests/onboarding.spec.ts) | 空白工作區、工具名稱與 ID、啟用與停用、三個工具欄位、受影響 Node 的版本與歷史快照 |
| [工具欄寬](../frontend/tests/column-width.spec.ts) | 隔離測試服務新增第三個合成工具。檢查一至三工具的表頭與各列對齊、分隔線數目、拖曳上下限、篩選後還原、水平捲動時的固定紀錄欄，以及第三欄的 Owner 獨立儲存。 |
| [Node 設定 API](../backend/tests/integration/test_node_settings.py) 與[瀏覽器操作](../frontend/tests/node-settings.spec.ts) | 新增、排序、切換工具及 2nd owner、多列儲存、衝突時保留草稿與整批回滾、稽核及手機版 |
| [遷移測試](../backend/tests/integration/test_migration.py) | 拒絕異質資料庫、鍵與限制、Legacy 快照、孤兒資料隔離、姓名、時間、附件、失敗續跑和對帳 |
| [交接第 8 項離線檢查](../backend/tests/unit/test_legacy_check.py)和[唯讀對帳](../backend/tests/integration/test_legacy_verify.py) | 無 MariaDB 連線時的 SQLite 檢查、結構及觸發器差異、未合併日誌、例外統計、報告權限、禁止寫入和續跑、父層與原文對應、附件所屬版本 |
| [Step 5 工作 API](../backend/tests/integration/test_work.py) | 驗證空白 Note 重試時核對版號且不新增空紀錄、rev_0003 升至 rev_0004 清除 Comment 且保留 Note、空值及版號，依 Rule ID 篩選修改紀錄、同名與跨版隔離、2nd Owner 狀態、工具篩選、Legacy 遷移後編輯、既有 2nd Owner 保留、封存唯讀及稽核回滾 |
| [Step 5 網頁編輯](../frontend/tests/work.spec.ts) | Legacy 標示與工作表編輯、分工具判定、QA 與 Review、Note 單行預覽前 20 字、長文開啟與清空、版本衝突選擇、失敗後只重試最新草稿、窄螢幕、慢速請求與切版保護 |
| [Step 6 並行寫入](../backend/tests/integration/test_autosave.py) | 前後版資料隔離、工具與 Owner 數、同欄競寫、不同 Rule 首次新增註記及稽核完整性 |
| [Step 6 即時儲存](../frontend/tests/autosave.spec.ts)及[佇列單元測試](../frontend/tests/field-queue.spec.ts) | Owner 逐次儲存、Note 關閉時只記一次、還原原文不寫入、伺服器版號、組字確認及取消、斷線後續寫、回應遺失、連續衝突、重新整理提示、儲存中禁止重複關閉及 3,000 條 Rule 的翻頁編輯 |
| [瀏覽器測試](../frontend/tests/) | 上傳進度與防重送、版本切換、Node、搜尋、註記、長文比較、灰色背景關閉與拖曳反白、Unicode、手機及側欄操作 |

最新結果與環境限制見[驗證紀錄](REVISION_WORKSPACE.md#驗證紀錄)。實機驗收仍須在公司指定版本執行，確認 MariaDB 修補狀態及真實業務輸入。

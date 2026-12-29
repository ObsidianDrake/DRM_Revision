# DRM_Revision 交接需求與實作對照

2026-12-29 更新。需求依據為同層目錄 DRMrevision_handoff 的 `29024ed` 及後續專案決議。OK、SG、R、OQ 和量測代號分別見交接包的 `docs/02_decisions.md`、`docs/03_requirements.md`、`docs/09_pending_decisions.md` 及 `legacy/findings.md`。

## 交接步驟核對

**專案 Step 1–6 已完成本機開發驗證，後續 P4 優先接上身分與授權。** [本專案計畫](PLAN.md#執行紀錄與接續工作)把網頁編輯和自動儲存分為 Step 5、6。交接包 `docs/06_next_steps.md` 的第 4 階段則涵蓋第 11–13 項，還包括登入與權限。以下採用交接包的 18 個項次，對照截至 2026-12-29 可核對的交付物。公司內部作業若缺少驗收紀錄，列為待查證。

| 交接項次 | 進度 | 已有成果與缺口 |
| --- | --- | --- |
| 1　閱讀交接與操作原型 | 完成 | 已記錄兩份 UI 原型的檢視結果與[五個目標](#五個目標與畫面)。 |
| 2　釐清決策 | 部分完成 | 已選定技術、MariaDB 和兩種匯入格式。權限、舊資料搬遷範圍及業務規則仍見[待決事項](PLAN.md#8-待決事項與近期工作)。 |
| 3　使用者會議 | 待查證 | 已有交接包 `meeting/meeting_guide.md`，尚缺負責人審閱及使用者決議紀錄。 |
| 4　資料模型 | 完成 | [資料字典](DATABASE_SCHEMA.md)與[四表 36 欄對照](FIELD_MAPPING.md)已建立。 |
| 5　drm_diff 輸出規格 | 部分完成 | 已有 [JSON v1 規格](REVISION_WORKSPACE.md#json-v1)與[範例](../samples/DRM.Reports.json)。尚待產生端確認名稱分隔、跨行描述、來源及重送規則。 |
| 6　合成資料 | 部分完成 | 有 `make legacy-sample`、[合成檔](../samples/)和[大量異動測試](../backend/tests/integration/test_api.py)。交接建議的獨立異動檔產生器尚未提供。 |
| 7　遷移工具與對帳 | 完成 | 已有[遷移指令](../README.md#legacy-sqlite-遷移至-mariadb)、隔離明細、附件核對、續跑與重跑驗證。 |
| 8　公司內舊庫驗證 | 合成演練完成，待公司內驗收 | 已提供[離線檢查及唯讀對帳](MIGRATION.md#交接第-8-項)，以 618,373 筆合成 Rule 驗證匯入與重跑。尚需對正式離線複本核對結構、觸發器、附件、別名與隔離資料。 |
| 9　匯入 API | 完成 | 已支援網頁與腳本單次匯入、重送和空版。[後續決議](PLAN.md#6-匯入與資料遷移)已取消預覽。 |
| 10　公司內產生端整合 | 待查證 | 仍需與 drm_diff 維護者核對同一次比對的輸出及實際寫入筆數，確認既有腳本的過渡方式。〔OQ-C8–C14〕 |
| 11　Revision 工作頁 | 完成本機驗證 | [網頁](../frontend/src/revisions/work/)已提供原文對照、分工具編輯、註記、修改紀錄、衝突提示和失敗重試。Step 6 已驗證[即時儲存](REVISION_WORKSPACE.md#即時儲存)、兩分頁連續競寫與 3,000 條合成 Rule 的工作頁。QA、Review 的正式條件仍待確認。 |
| 12　導覽與篩選 | 部分完成 | 已有專案樹、版本切換、名稱搜尋、Type 篩選及分頁。網頁可切換單工具並篩選 Owner 狀態。Rule 排序尚未實作，分組方式待確認。 |
| 13　身分與授權 | 待實作 | 有[身分與群組資料表](../backend/app/database/models/identity.py)。登入、腳本驗證、Node／工具存取檢查及稽核人員身分尚未接通。〔R6、R8、R60–R61〕 |
| 14　正式主機與負載 | 待驗收 | 已有[打包及部署方式](DEPLOYMENT.md)與[本機百人單欄寫入測試](TESTING.md#即時儲存與並行寫入)。仍需在指定版本與內網環境驗證持續與批次負載、延遲、鎖等待與復原。〔R20、R50〕 |
| 15　團隊腳本及管理功能 | 部分完成 | 有[腳本匯入](../scripts/import_revision.py)與查詢 API。尚缺條件批次指派、批次勾選、依篩選匯出，以及週報和快照的替代流程。〔R22、R34、R65、R68–R69〕 |
| 16　舊腳本轉接 | 待查證 | 需逐支記錄直接讀寫舊庫的腳本、維護人、替代方式與驗收結果。〔R42〕 |
| 17　代表使用者試用 | 待驗收 | 需由不同團隊的 Owner、Reviewer 和主管在公司 Windows Chrome 驗證實際工作流程。〔R30–R34〕 |
| 18　正式切換 | 待執行 | 仍需演練停止舊寫入、最後遷移、人工對帳、備份還原與[失敗回復](MIGRATION.md#5-正式切換與回復)。 |

另有兩項已確認需求要在 P4 追蹤。主管需要能由進度數字回查明細，開發者需要使用數據。現有 Type 筆數只統計異動種類，完成率與待 Review 數量的算法仍待確認。跨版本 Rule 歷史及跨 Node 比較保留為討論項目。〔OK-42、OK-50–52、OK-67、R34、R52、R63〕

**遷移後可接續工作。** [版本檢查](../backend/app/revisions/catalog.py)只限制已封存的 Revision。Legacy 來源及舊版的 Activate、Done 均不影響工作表編輯。封存條件待與使用者討論，保留 `archived_at` 欄位，遷移時不自動封存。〔2026-12-29 專案決議〕

## 目前實作

同一次 DRM 改版中，網頁與 API 可按 EDA 工具分別記錄判定、QA 與 Review。每一版保存比對結果，單靠差異無法推導整本 DRM 的規則。〔R1–R8、OK-10、B8〕

| 主題 | 實作和待確認事項 |
| --- | --- |
| 版本 | [資料模型](../backend/app/database/models/revisions.py) 支援同一 Project 的多次 Revision 和目前版本指標。已可切換與下載各版原檔。〔R1、R10、B6〕 |
| 工作 | [工具工作](../backend/app/database/models/work.py) 依異動和工具分開，1st、2nd 各自判定，一個工具一份 Review。允許 2nd 的工作可以先保留未判定狀態。〔OK-12–18、R3–R4、A5、D6〕 |
| 狀態與期限 | 每個 Owner 一個狀態，支援未處理、Coding、Wording、Reject、Reject-Completed。不同工具分別指定到期日。網頁已能編輯，完成條件待確認。〔OK-15、OK-17、R5、R7、R13〕 |
| 類別 | [Parser](../backend/app/reports/parsers/changeset.py) 區分三種異動，Type 欄顯示 New、Modified、Remove。JSON 依 rule_type 轉換，略過 SAME，保留 [MTSK] 等名稱前綴。〔2026-12-24 專案指示、A7、B9、R12〕 |
| 稽核與並行 | [編輯服務](../backend/app/revisions/editing.py) 核對欄位版號並在同一交易記錄稽核。未整合登入，actor 可空白。本機模擬 100 人競寫已逐筆核對結果與稽核，正式主機尚待驗證。〔R6、R20〕 |
| 匯入 | 匯入新的 CPreport 或 JSON 即建立一筆 Revision，無須額外操作。[提交服務](../backend/app/revisions/importing.py) 核對原檔、目標、工具快照與期限。試行規則依同一 Project 內的檔案位元組判重，正式規則待確認。〔2026-12-23 專案指示、R1、R10、R67、B1、B4〕 |

### Node 的工作配置

EDA 工具代碼與名稱由部署環境的 `eda_tools` 提供。使用者在「設定」新增 Node，選擇啟用的工具與角色。實際需要 2nd owner 的 Rule 仍可逐條不同。多工具 Node 的每條 Rule 都要能分別追蹤各工具的狀態。〔OK-10–14、R4、A5〕

[Node 設定](../frontend/src/revisions/NodeSettings.tsx) 會影響後續匯入，每一版保存自己的工具與角色配置。若啟用兩個支援 2nd 的工具，一條 Rule 最多有四份 Owner 判定、兩份 Review。允許同一版出現同名 Rule，使用 ID 逐一追蹤。〔OK-14、C6、SG-08、SG-09〕

## 五個目標與畫面

負責人確認的方向是操作直覺、流程順暢、主管快速取得可用數據、便於維護擴充、方便其他團隊取得資料。已離線檢視 `ui/04_recommended_layout.html`，並在 Chrome 切換 `ui/07_interface_and_flow.html` 的五個畫面。以下為採用建議，原型只用合成資料，未經使用者會議定案。〔OK-63–69、OQ-A12、交接包 `ui/README.md`〕

| 使用者的工作 | 建議保留或補足的操作 |
| --- | --- |
| Owner 找到要處理的 Rule | 保留專案樹，加上待辦、未指派和搜尋。舊資料有 41% 沒填 owner，不能只顯示指派給我的工作。〔D1、D2〕 |
| Owner 和 Reviewer 逐條核對 | 主表並列各工具的精簡狀態和 Review，選取一列時在右側或下方顯示條文。保留 [Inline／Split 原文比較](../frontend/src/diff/DescriptionDiff.tsx)，條文長或主區狹窄時可放大。〔R30–R32、SG-14〕 |
| 人員或腳本匯入 | CPreport 和 [JSON v1](REVISION_WORKSPACE.md#json-v1) 共用匯入 API。單次上傳即建立 Revision 並分塊保存原檔。JSON 的 report、reports 只記錄路徑，直接從 rules 取得異動。〔2026-12-24 專案指示、R10–R13、OQ-A8、SG-10〕 |
| 主管查看進度 | 分開顯示已判定、待 Review、逾期與無異動。點數字回到篩選結果。進度公式需另行確認。〔OK-67、R34、R63、B13〕 |
| 其他團隊取用 | 優先提供與畫面相同篩選條件的查詢及匯出。是否需要額外開放唯讀檢視待負責人決定，瀏覽器維持經後端讀寫。〔OK-69、OQ-A9、R22、R34〕 |

## 實測與遷移風險

- 同一 Node 下重複建立 Project 會回 409，指定既有 Project ID 即可追加 Revision。[兩次改版驗證](REVISION_WORKSPACE.md#驗證紀錄) 涵蓋同檔名不同內容、節錄確認、空異動和重送。
- 正式名稱分隔方式及跨行規則待確認。合成輸入已涵蓋名稱含空格、同名兩筆、中文、長文和 Inline／Split 比較。標記為 Implicit 的條目暫不自動判定。〔C4、C5、B10、OQ-A8〕
- 已測試單版 14,677 筆。[查詢服務](../backend/app/revisions/queries.py) 分頁回傳工作摘要，條文與原檔按需讀取。〔A3〕
- 交接統計有 12,015 次 Revision、618,373 筆 Rule，包含 6,232 次空 Revision、3,879 筆找不到上層的 Rule、54 組同版重名。另有 8,933 筆 Modified 缺少新舊標記、50,612 筆有 Reviewer 名字卻未勾選。建議保留舊 ID、原文和無法對應的值，逐類對帳，不能從名字推定已 Review。這些數字來自交接資料，未接觸公司實庫。〔A1、B1、B13、C1、C2、C6、D5、交接包 `docs/08_legacy_migration.md`〕

## 進入下一階段前

1. **負責人與開發者**確認舊資料全搬或分批，以及原報告檔範圍。資料模型應能容納歷史資料，實際切換量另定。〔OK-03、OK-63、R40–R42、OQ-D8〕
2. **負責人與使用者**確認哪些 Rule 需要 2nd owner、QA 與 Review 條件及完成率算法。原型 04 預設兩位 owner 都 Coding，07 預設看 1st，不能據此定案。〔R62–R64、D8、交接包 `meeting/meeting_guide.md` 第 1 至 4 題組〕
3. **開發者與 drm_diff 維護者**確認名稱邊界、DER／MTSK 來源、Implicit、空異動、重送行為及現有腳本。只需合成範例和欄位規格。〔B9–B12、F9、R66–R67、OQ-A8、OQ-C8–C14〕
4. **上線與對外提供資料前**，負責人確認群組寫入、跨團隊閱讀、唯讀查詢及統計粒度。開發者驗證封閉環境能否使用 Gitea 登入、正式 MariaDB 與 RHEL 環境及多人負載。〔OQ-A3–A6、OQ-A9、OQ-A11、OK-63、[部署文件](DEPLOYMENT.md)〕

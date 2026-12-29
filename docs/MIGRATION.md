# Legacy 遷移與對帳設計

2026-12-29 · 交接第 8 項已完成合成複本演練，公司內複本待驗收 · [操作步驟](../README.md#legacy-sqlite-遷移至-mariadb) · [資料模型](DATA_MODEL.md) · [逐欄對照](FIELD_MAPPING.md) · [資料字典](DATABASE_SCHEMA.md)

**目標是任何納入範圍的來源都能追到目標或隔離原因。** 開發環境只用合成資料，正式資料與結果明細留在公司內。Legacy 是公司共用的 SQLite 系統。新建目標是獨立的 MariaDB 10.2.34 空庫。〔OK-03、OK-60、OK-63、G1、G2、2026-12-22 專案指示〕

## 交接第 8 項

對應交接包 `docs/06_next_steps.md` 的第 8 項。公司內執行時應由維運人員先取得已完成備份的離線複本，讓各次檢查都使用同一份來源。以下指令適用於已建置的 Linux 單檔。Makefile 版本見 [README](../README.md#legacy-sqlite-遷移至-mariadb)。

```sh
./DRM_Revision legacy-check --source /path/to/legacy.sqlite --report-dir /private/checks
./DRM_Revision init-db --config /private/config.yml --target-db drm_rehearsal
./DRM_Revision legacy-import --config /private/config.yml --source /path/to/legacy.sqlite --target-db drm_rehearsal --report-dir /private/checks
./DRM_Revision legacy-verify --config /private/config.yml --source /path/to/legacy.sqlite --target-db drm_rehearsal --report-dir /private/checks
```

1. **先核對來源。** `legacy-check` 不讀服務設定或連線 MariaDB。以 SQLite 唯讀模式檢查複本，將表、欄位、索引、觸發器與[交接版基準](../backend/app/legacy/baseline.sql)比對。基準取自交接版本 `29024ed` 的 `legacy/legacy.schema`，只在記憶體中建立。程式不執行來源的觸發器。
2. **確認待審差異。** `blocked` 表示檔案無法檢查或資料結構不相容，回傳非零退出碼。`review` 表示已完成檢查，有差異須由負責人核對。資料表定義、觸發器與索引按 SQLite 儲存的 SQL 文字比對，排版、預設值或外鍵差異也可能列為 `changed`。合成匯出未包含執行中的舊觸發器。請勿為了消除差異修改來源複本。
3. **匯入獨立候選庫。** 選用已確認的 EDA 工具與 Node 別名。要保全原檔時，檢查、匯入與驗證均加上 `--reports-dir /path/to/reports`。僅在舊時區已確認時，於匯入與驗證加上相同的 `--source-zone`。完成前請勿啟動指向候選庫的網頁服務。
4. **單獨驗證。** `legacy-verify` 在同一把遷移鎖下檢查已完成批次，核對來源、轉換設定、附件、目標內容摘要及每筆映射。它拒絕空庫與未完成的批次。已中斷的遷移需要在核對原因後明確使用 `legacy-import` 續跑。技術檢查的 `accepted` 只代表程式對帳完成，切換仍需人工驗收。

| 報告欄位 | 核對重點 |
| --- | --- |
| `schema` | `missing`、`extra`、`changed` 分別列出缺少、新增與定義有差異的物件。資料表集合、欄名、宣告型別、隱藏欄位或主鍵不符會阻擋匯入。 |
| `rows`、`missing_parents`、`duplicate_name_groups` | 逐表來源數、找不到直接上層的筆數與同版重名組數。上層隔離可能造成更多子列隔離，請逐筆核對匯入報告的 `isolated`。 |
| `distributions`、`name_counts` | 分列異動類型、1st／2nd 狀態、兩組 QA 與 Review。未知代碼歸入 `invalid`，每筆無效 Rule 的首個原因列入 `invalid_rules`。姓名只統計不同的非空原始寫法。 |
| `revisions`、`project_progress_mismatch` | 按舊狀態列出空版。以所有直屬 Rule 重算 `total_rules` 和 `done > 0` 的 `finish_rules`，與儲存值分別比對。Project 另按舊觸發器公式核對，差額以來源 ID 列出。 |
| `attachments` | 未指定目錄時為 `null`。已指定時列出唯一配對數及其餘 Revision ID 與原因。匯入後比對附件所屬版本、檔名、長度與完整內容摘要。 |
| `snapshot_digest`、`plan_digest`、`run_id` | 三份報告的來源摘要相同。匯入與驗證的計畫摘要、批次、各表筆數及逐版結果一致。驗證回報 `verify_only=true` 與 `added=0`。 |

前置檢查、匯入、唯讀驗證三種報告分別使用 `legacy-check-`、`legacy-日期`、`legacy-verify-` 作為檔名前綴。報告以 UTC 時刻命名、以 0600 建立。即使只有結構、ID 與統計也須留在公司內。正式複本、舊資料的實際範圍、觸發器差異、別名、隔離例外與附件清冊仍須由公司內部核准。

### 合成複本演練

2026-12-28 以本機 Python 3.9.25、MariaDB 13.1.2 和獨立的隨機測試庫執行。以下秒數為單次指令的實測時間。測試結束已釋放候選庫。

| 合成資料 | 離線檢查 | 匯入及對帳 | 唯讀驗證 | 結果 |
| --- | --- | --- | --- | --- |
| 7 版、14,686 筆 Rule，含一份可配對的附件 | 1.14 秒 | 4.87 秒 | 2.27 秒 | 14,685 筆對應、1 筆隔離。附件內容與所屬版本吻合。另用 PyInstaller 單檔核對耗時 2.55 秒。 |
| 49 版、618,373 筆 Rule，未提供附件 | 7.64 秒 | 129.08 秒 | 51.26 秒 | 618,372 筆對應、1 筆隔離。MariaDB 回報資料與索引估計共 837,206,016 bytes。 |

兩組均檢出合成資料內 1 筆缺少 Revision 的 Rule、1 個總數不符的 Revision 和 1 組同版重名。來源摘要、逐表結果與每版對帳一致，唯讀重跑新增 0 筆。產生第二組時使用 `make legacy-sample SOURCE=storage/scale.sqlite EXTRA_RULES=618364`。範例原有 9 筆 Rule，額外資料每版最多 14,677 筆。這次只對齊交接基準的 Rule 總數，真實的 12,015 版分布、資料內容、附件量、索引與機器效能仍須在公司內量測。〔A1、A3〕

本次 `make lint`、前端建置和 `make executable` 通過。後端 102 項測試全數通過，包含 MariaDB、隔離 Traefik-API、遷移錯誤注入，以及禁止唯讀對帳寫入空庫或未完成批次。正式 RHEL 8.10、Python 3.9.10、MariaDB 10.2.34 的相容性與安全修補狀態仍須另行確認。

## 1. 範圍和決策

| 項目 | 處理方式 |
| --- | --- |
| 資料模型容量 | 以完整 Legacy 四表驗證，包含空 Revision、同名異動、重複匯入和無法歸屬資料。〔A1、B1、B4、C6〕 |
| 上線實際搬遷量 | 待負責人和開發者決定全搬、只搬選定工作或舊庫唯讀。選擇部分時明列篩選條件、截止點及必要祖先資料。不能僅以 Activate 判斷進行中。〔E1、E2、B13〕 |
| 舊附件、快照 | 另列檔案清冊、來源、大小、檢查碼與可核對的 Revision。舊報告檔名可能重複，關聯不明就列例外。約 245 份週快照先獨立保全，待決定保留方式。〔B6、G4、OQ-D8〕 |
| 資料庫邊界 | 只在指定候選庫寫入。禁止使用目前工作區進行試跑。 |
| 使用者與腳本 | 由負責人確認別名、權限、舊 Review 人名用途。盤點每個直接寫庫、匯入、批次指派、週報及快照腳本的維護人、欄位和替代方式。〔B12、D1、D5、G4、R42〕 |

## 2. 執行順序與失敗邊界

1. **取得靜態複本。** 在公司內由維運人員提供一致的唯讀複本與檔案清冊。遷移器不開啟 NFS 上正在使用的檔案。核對來源資料表、欄位和觸發器與交接包差異，特別檢查早期連結表殘留。無法解釋的結構差異先列為阻擋項。〔G1、G2、交接包 `docs/08_legacy_migration.md` 第 2、8 節〕
2. **固定輸入。** 計算來源快照摘要及計畫摘要。計畫包含來源名稱、範圍、欄位對照版本、時區、別名表、例外決議、檔案清冊與轉換程式版本。寫入 `migration_runs`，先產生與目標無關的來源基準報告。
3. **建立空目標。** Step 2 已另建 Alembic 基線，先驗證版本與設定。載入工具、歷史政策及已核對身分。依 Node → Project → Revision → Rule 順序匯入，所有關聯使用本批次舊 ID 對照。正式權限尚未確認前不開放一般寫入。
4. **以一個 Revision 為單位提交。** Node 和 Project 分別建檔並提交各自對照。一個 Revision、來源工具快照、原檔、異動、Owner、Review、備註、來源對照及遷移稽核同交易寫入。可預期的壞資料逐筆保全並隔離。非預期 SQL、檔案或稽核失敗需整版回滾，回滾後另記失敗。無父層的來源獨立批次隔離，逐表收尾檢查所有來源 ID。〔R6、R40、R41〕
5. **建立預設版。** 僅在能確認目標時寫入 `project_heads`。遇到斷鏈、同檔名多次匯入、最新為空版等未定案例，保留所有版本、列待確認，允許先從版本清單選擇。不可僅按檔名排序或以 Done 決定預設版。〔B3、B4、B6、B13〕
6. **稽核並封存結果。** 開始檢查後切到 checking。產生表級、欄位級、逐版及例外報告。沒有未說明的差額，且所有核准項都能追溯到來源，才可標記 accepted。正式上線仍須完成第 5 節核對。

### 重跑原則

- 同一來源與計畫重跑時沿用相同 run。逐筆透過 `(run_id, source_table, source_id)` 核對，完整提交者只驗證，不再新增。前次失敗的 Revision 由交易起點重做。逐次保存本次輸入、開始及結束時間、跳過和重做數量的報告。
- 同一 run 一次只允許一個執行器。目標列已被修改、對照不完整或原值不一致時停下該批次，不能用來源覆寫人工編輯。已 accepted 的批次只供核對。
- 更換快照、別名、範圍或轉換規則一律改用另一個空的候選庫試跑。這個方案以離線切換為前提，沒有宣稱能對已開放的新庫做增量合併。〔設計提案，OQ-D9〕

## 3. 對帳規格

每張來源表分開計算，先算來源 ID 的數量，再核對衍生的工具工作。下列基準來自交接包 `docs/08_legacy_migration.md` 第 7 節及 `legacy/findings.md`，日期為 2026-12-14 至 12-15。正式試跑須重算當次複本。

```text
source_count = excluded_count + selected_count
selected_count = mapped_source_count + isolated_count
mapped_rule_count = change_count = legacy_tool_work_count = first_owner_count
owner_count = first_owner_count + second_owner_count
```

第三式只限同一批次 Legacy，排除新匯入。多個舊 Node 經確認對到同一 Node 時，另列 alias 合併清單。警告是已對應或隔離資料的屬性，不能重複加進筆數。

| 核對項目 | 交接基準 | 驗收方式 |
| --- | --- | --- |
| 四表 | Node 11、Project 1,192、Revision 12,015、Rule 618,373 | 逐表核對舊 ID 集合，避免漏一筆又重複一筆造成總數正常。〔A1〕 |
| 類型 | New 311,554、Modified 207,051、Remove 99,768 | 逐類分列對應、隔離、排除。來源類型和使用者分類分開。〔A7〕 |
| 1st 狀態 0～4 | 127,541／443,570／38,883／3,171／5,208 | 由 owner_no=1 的目標代碼分組對回來源。〔A6〕 |
| 2nd 狀態 0～4 | 535,159／69,160／9,776／182／4,096 | 有位置時用目標代碼。無 2nd 列時單列「來源預設 0、未建位置」，合併核對來源 0。不能為了對帳生出 535,159 個人工作業。〔A5〕 |
| 空版與舊狀態 | Done 10,696、Activate 1,319。空版 6,232，其中 Done 5,719、Activate 513 | 交叉核對舊狀態及實際子列。空版不得計成有內容且審查完成。〔B1、B13〕 |
| 舊計數 | 12,015 版中 finish 和 total 分別各有 1 筆不一致 | 對每版用來源 Rule 數和 `done > 0` 重算，不含 2nd、QA、Review。比對舊計數及新結果加隔離明細。保留原本差異，不能預設兩筆就是同一版。 |
| 人名與勾選 | owner 293、sc_owner 34、editor 60、qa_editor 44、reviewer 48 種寫法 | 用原始名稱集合核對，列已對應、空值、無候選、多候選、自動來源。分開核對兩個 QA 及一個 Review 的勾選數。〔D1、D5〕 |
| 異常和重名 | 缺上層 3,879、同版重名 54 組、未標記 Modified 8,933 | 分別核對隔離 ID、同名分組內所有 ID、原文逐字一致性。若只有這 3,879 筆被隔離，預期映射 614,494 條，實際以報告為準。〔C1、C6〕 |

舊版進度另依觸發器驗算。Project 的分子為所屬各版 finish_rules 合計，分母為 total_rules 合計與 1 取較大者，沒有任何版本時另外檢查 NULL。此算法只用來對帳，不作為新完成率。〔交接包 `legacy/legacy.schema`、R63〕

### 必須列入報告的例外

| 例外 | 結果 |
| --- | --- |
| 未核准的 Node 合併、同 Node 同名 Project、缺父層、無效代碼 | 隔離原始列，列出受影響的下層 ID、原因與負責人。 |
| 同名 Rule、兩人判定不一致、重複匯入、同版自比 | 逐筆保留，不做去重或推測改名。〔B3、B4、C6、D6〕 |
| Modified 缺標記或含未知標記 | 留原文與警告，可查閱整段，不推測任一側。〔C1～C3〕 |
| 姓名未對應、有 Reviewer 名字未勾選、勾選條件與現行規則不同 | 保留舊值。確認 50,612 筆名字未勾的情況沒有變成已 Review。2nd QA 599 筆中有 527 筆 sc_done=0 仍須保留。〔D5、D8、交接包 `docs/08_legacy_migration.md` 第 3 節〕 |
| 附件缺失或多重候選 | 列出待人工確認的 Revision、候選與判斷依據。不能用同名附件自動覆蓋。〔B6、OQ-D8〕 |

## 4. Step 2 最小試跑清單

- [x] 依交接 schema 建合成 Legacy 庫，測四表、兩組 0～4 代碼、三種勾選、空值和不同格式日期。
- [x] 測姓名碰撞、AUTO、無 2nd 及只有 2nd QA 的情況。檢查無人被自動認領，沒有跨工具複製。
- [x] 測斷鏈、空版、缺父層、同名 Rule、重複匯入、破損差異標記、原始小於號、長文、中文及換行。
- [x] 對同一輸入連跑兩次，第二次新增數為 0。注入原檔與稽核寫入失敗，確認整版回滾後可續跑。
- [ ] 在 MariaDB 10.2.34 驗證建表、升級、外鍵、索引及檔案限制，量測 14,677 條單版與完整量級的耗時及容量。〔A1、A3、C4〕
- [ ] 交付批次摘要、逐欄分布、逐版差額、來源與目標對照、隔離清單、附件核對表、重跑結果。含真實名稱和條文的報告只留公司內。

Step 2 的 JSON 報告已包含批次、分布、逐版差額、隔離 ID、附件驗證數與重跑結果。逐列對照和附件清冊分別在 `legacy_rows` 與 `migration_runs.manifest`，完整的人工核對與正式交付仍待公司內試跑。開發測試的規模與限制見[驗證紀錄](REVISION_WORKSPACE.md#驗證紀錄)。

## 5. 正式切換與回復

先完成公司唯讀複本試跑、備份還原、腳本替代和使用者驗收。正式切換先暫停舊寫入及排程，取得最後一致複本，在新空庫重跑。檢查逐項結果與已核准例外，再切換服務、逐一確認讀寫與稽核。來源庫保留唯讀。〔R40～R42、OQ-D5、OQ-D9〕

請在開放編輯前保留對帳報告與候選庫備份。未封存的 Legacy 工作表可在 MariaDB 編輯，修改會留下稽核紀錄，SQLite 複本與 `legacy_rows.raw_record` 保留原值。工作表寫入後，`legacy-verify` 和重跑的 `legacy-import` 會因目標內容已變動而停止。需要重驗時，請使用編輯前的備份。

開放前核對失敗，保留候選庫與報告供調查，恢復舊服務。開放後若需退回，先停止新寫入、備份增量和稽核。其他工具工作與分工具期限在舊庫沒有對應欄位，須先確認增量保全、人工接手和核對結果，不能直接回切丟棄新資料。〔OK-10、OK-17、OQ-D9〕

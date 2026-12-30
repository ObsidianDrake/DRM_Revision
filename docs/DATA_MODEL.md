# Step 1 ｜ DRM 改版與工作分工

2026-12-22 · 設計提案 · 交接基準 `DRMrevision_handoff@29024ed`

[計畫](PLAN.md) · [資料字典與交易](DATABASE_SCHEMA.md) · [Legacy 逐欄對照](FIELD_MAPPING.md) · [遷移與核對](MIGRATION.md) · [MariaDB 建表草案](schema/step1.sql) · [Alpha 驗收資料](schema/acceptance.sql)

**一條異動只存一份原文，每個工具各自判定與 Review。** 例如 Alpha 的 Rule A 可能要做四份 Owner 判定，但只有兩份 Review。打開前一次 Revision，仍會看到當次的原文、工具、期限和判定。〔OK-10、OK-12～OK-17、R1～R7〕

本次從空白 Schema 設計。公司使用中的 Legacy 是需要完整對照的資料來源。實作由 [Alembic rev_0001](../backend/migrations/versions/rev_0001.py) 起始。既有 Revision 工作區可執行 `make migrate` 更新至 [rev_0003](../backend/migrations/versions/rev_0003.py)。框架預覽資料庫不納入遷移。〔2026-12-22 專案指示、OK-01、OK-03、OK-63〕

## 1. 核心關係

下圖用實體表名。圖中一條 Rule 指某次 Revision 的一筆異動。每次改版只保存差異，首次匯入也可能已有 Modified 和 Remove。從這些資料無法列出整本 DRM。〔B8、R1〕

```mermaid
erDiagram
    nodes ||--o{ projects : contains
    projects ||--o{ revisions : records
    projects ||--o| project_heads : selects
    revisions ||--o| project_heads : current
    revisions ||--o{ revision_files : retains
    revision_files ||--o{ revision_file_chunks : continues
    revision_files ||--o{ revision_file_spans : indexes
    revisions ||--|{ revision_tools : snapshots
    tools ||--o{ revision_tools : identifies
    revisions ||--o{ rule_changes : lists
    rule_changes ||--o{ change_sides : describes
    rule_changes ||--|{ tool_work : requires
    revision_tools ||--o{ tool_work : covers
    tool_work ||--|{ owner_work : assigns
    rule_changes ||--o{ annotations : annotates
    rule_changes ||--o| change_categories : classifies
    rule_categories o|--o{ change_categories : selects
```

| 畫面上看到的內容 | 一筆資料代表什麼 | 如何識別 |
| --- | --- | --- |
| Project | Node 下的一本文件或工作專案 | `projects.id`。名稱只在同一 Node 的使用中專案內唯一。 |
| Revision | 一次前後版本比較 | `revisions.id`。版本標籤、檔名、匯入時間都可以重複。 |
| 目前版本 | 開啟 Project 時的預設 Revision | `project_heads` 每個 Project 至多一筆。無法判定時列出版本供選擇。 |
| 工具與期限 | 本次改版確認的工具、可否使用 2nd、規則版本及期限 | `(revision_id, tool_id)`。修改預設值只影響後續匯入。 |
| Rule 列 | 本次比較的一筆異動，包含 Rule、DER 或 MTSK | `rule_changes.id`。允許同版同名，來源識別與排序欄分開。 |
| 對照窗格 | 本次異動的一側原文 | `(change_id, side_code)`，每側至多一筆。 |
| 工具工作與 Review | 這一條異動在一種工具的一次工作 | `tool_work.id` 唯一對應 `(change_id, tool_id)`。Review 直接放這一列。 |
| Owner、判定與 QA | 工具工作中的一個 Owner 位置 | `(work_id, owner_no)`，只允許 1 或 2。指派換人仍可追查原位置。 |
| Comment、Note | 一條異動或其指定欄位的文字 | `(change_id, target_key, annotation_kind)`。逐項獨立儲存。 |

這些識別碼也用於 URL、草稿、版本衝突和稽核。切換 Project 或 Revision 時，尚未完成的請求仍帶原識別碼。伺服器逐層驗證歸屬。清單排序、篩選及同名 Rule 都不會改變寫入目標。〔設計提案，R6、R20、C6〕

## 2. 設定、角色與歷史

```mermaid
erDiagram
    nodes ||--o{ node_aliases : recognizes
    nodes ||--o{ node_tools : configures
    tools ||--o{ node_tools : enables
    workflow_policies ||--o{ node_tools : defaults
    workflow_policies ||--o{ revision_tools : applies
    principals ||--o{ principal_aliases : matches
    principals ||--o{ team_members : joins
    teams ||--o{ team_members : includes
    teams ||--o{ team_scopes : grants
    nodes ||--o{ team_scopes : limits
    tools ||--o{ team_scopes : limits
    principals o|--o{ owner_work : owns
    principals o|--o{ tool_work : reviews
    principals o|--o{ audit_events : performs
    migration_runs ||--o{ legacy_rows : reconciles
```

兩張圖只展開主要關係。每個 Owner 的 Editor、QA 執行人與各項操作人也會指向 `principals`。Legacy 的每筆來源記錄與目標關係見[欄位對照](FIELD_MAPPING.md)。

### Node 與工具配置來源

服務啟動時依 [eda_tools](DEPLOYMENT.md#eda-工具清單) 同步 `tools`。每個 Node 在「設定」建立，工具開關和 2nd owner 設定記錄在 `node_tools`。建立 Revision 時，把所有適用的設定複製至 `revision_tools` 並引用不可變的規則版本。每筆異動各建立一份對應的工具工作，期限分別記錄。Legacy 只為來源工具建立工作快照。〔OK-12、OK-13、OK-21〕

### 三個不同的問題

1. **這條 Rule 需要 2nd 嗎？** Node 提供可用範圍，這條 Rule 的各工具工作分別決定。系統不自動分配人員。〔OK-41、R4〕
2. **誰負責、誰動手？** Owner 是指派對象，Editor 是最後改判的人。QA 另記實際操作人。人員可加入多個團隊，1st 和 2nd 沒有先後順序，也不預設來自不同團隊。〔OK-11、OK-14、OQ-A6、D1、D6〕
3. **誰 Review？** 每份工具工作有一個 Review 狀態及執行人，兩個 Owner 共用。若將來需要預先指定人選，另加指派欄位。舊庫有姓名卻沒有勾選的 50,612 筆只保存來源證據。〔OK-14、D5〕

| 2nd 情形 | `second_state` | `owner_no=2` | 清單或統計 |
| --- | --- | --- | --- |
| 工具不支援，或已確認此條不需要 | `none` | 無 | 不計缺人 |
| 需要，尚未指派 | `required` | 有，無人名與帳號 | 列為未指派 |
| 需要，已有指派 | `required` | 有 | 與 1st 分開判定 |
| 尚待確認或舊資料不足 | `unknown` | 有證據時保留該列，否則不建 | 單列待核對，不能推斷缺人或完成 |

新資料不允許在不支援 2nd 的工具建立第二列。若 2nd 已有工作，停用 Node 選項不能清掉該列，取消個別工作的處理方式待確認。歷史資料有名字但無法連結帳號時，另列「身分待對應」。〔設計提案，A5、D1、R4、R41〕

### 判定與統計

每個 Owner 只有一個狀態，依序編碼為 0 未處理、1 Coding、2 Wording、3 Reject、4 Reject-Completed。兩人可以不同。QA 屬於各 Owner，Review 屬於工具工作。狀態改變不直接等於結案。〔OK-14～OK-16、R5、D6〕

統計先分開列出異動數、工具工作數、指定的 Owner 位置數、已判定數、QA 勾選數、Review 勾選數和待核對數。分組前各自彙總，避免第二位 Owner 讓 Review 被算兩次。無異動、缺少資料、未判定三者分開。完成率、改判後是否清除勾選及何時結案由規則版本定義，未確認前不顯示推算的百分比或完成時間。〔R62～R64、B13、G3〕

## 3. 用 Alpha 驗證設計

[可重現的合成案例](schema/acceptance.sql) 有同一 Project 的兩次改版。第一版新增 Rule A，第二版修改 A、新增 B、移除 C。只有第二版的 A 在兩個工具都需要 2nd。案例中的類型與日期僅供試算。

| Revision | 異動 | 工具工作 | Owner 位置 | Review 狀態 | 已勾 Review |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10，V1 → V2 | 1 | 2 | 2 | 2 | 0 |
| 20，V2 → V3 | 3 | 6 | 8 | 6 | 0 |

以 Revision 20 的 Rule A 為例，Tool One 的 1st 是 Coding、2nd 是 Wording。Tool Two 兩人都是未處理。切回 Revision 10，Rule A 維持未處理。即使兩版具有相同的來源鍵 `a`，兩筆異動 ID 仍分別是 101 和 201。

SQL 範例只示範關聯與計數。Step 2 另測試原檔、草稿、稽核、空版、同名、舊資料異常及並行更新，並用同一組異動驗證 Beta、Gamma 和單工具 Node。〔[計畫第 4 節](PLAN.md#4-第一個端到端驗收案例)〕

## 4. 需要決定的事項

| 時點 | 決定人與問題 | 暫行設計 |
| --- | --- | --- |
| Step 2 遷移 | 負責人與開發者選擇 Legacy 全搬、部分搬或留舊庫查詢，確認原始附件及週快照範圍。〔OQ-D8、G4〕 | 支援全量欄位，先用合成資料。保留無法對應的值與原因。 |
| 工作配置 | 負責人與不同 Node 的使用者確認誰判定需要 2nd、兩位 Owner 是否分屬不同團隊。〔OQ-A6、討論 10〕 | 工具、角色位置、團隊獨立。未決部分保留 unknown。 |
| 判定及統計 | 負責人與使用者確認四個狀態的含義、QA、Review 條件、取消勾選、完成率。〔R62～R64、D8〕 | 沿用單一狀態欄位，保留 QA 與 Review 各自的事實，只依同一工具套用規則。 |
| 匯入與權限 | 開發者和 drm_diff 維護者確認格式及重送識別。負責人確認群組可見性、寫入範圍及其他團隊存取。〔OQ-A4、OQ-A5、OQ-A8、OQ-A9〕 | 支援網頁和腳本共用服務，請求重送可辨識，不以檔名判重，不預先授權。 |

交接包的 `docs/02_decisions.md` 第一節與 `docs/03_requirements.md` 為需求基準。SQL、兩份 UI 原型及匯入格式草案供參考。跨版本或跨 Project 的 Rule 身分可後續用獨立識別與關聯表連到多個 `change_id`。目前只留穩定 ID，不自動串接同名或改名紀錄。〔OK-50～OK-52、E3、C6〕

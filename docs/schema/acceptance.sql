-- Synthetic relational example only. Use a dedicated empty scratch schema after step1.sql.
-- Run as one transaction and roll back. IDs, digests, rules and policy are placeholders.
START TRANSACTION;

INSERT INTO nodes (id, code, sort_order) VALUES (1,'Alpha',1);
INSERT INTO tools (id, code, display_name) VALUES (1,'tool_one','Tool One'), (2,'tool_two','Tool Two');
INSERT INTO workflow_policies
    (id, policy_code, policy_version, format_version, definition, created_at)
VALUES (1,'example',1,1,'{"mode":"example"}','2026-12-01 00:00:00');
INSERT INTO node_tools (node_id, tool_id, policy_id, allow_second, sort_order)
VALUES (1,1,1,1,1), (1,2,1,1,2);
INSERT INTO projects (id, node_id, name, created_at)
VALUES (1,1,'Project A','2026-12-01 00:00:00');
INSERT INTO revisions
    (id, project_id, source_kind, import_key, request_digest, from_label, to_label,
     source_manifest, content_state, imported_at, recorded_at)
VALUES
    (10,1,'web','web:01','11111111111111111111111111111111','V1','V2',
     '{}','changes','2026-12-01 00:00:00','2026-12-01 00:00:00'),
    (20,1,'web','web:02','22222222222222222222222222222222','V2','V3',
     '{}','changes','2026-12-02 00:00:00','2026-12-02 00:00:00');
INSERT INTO project_heads (project_id, revision_id) VALUES (1,20);
INSERT INTO revision_tools (revision_id, tool_id, tool_label, allow_second, sort_order, policy_id, due_on)
VALUES (10,1,'Tool One',1,1,1,'2026-12-03'), (10,2,'Tool Two',1,2,1,'2026-12-04'),
       (20,1,'Tool One',1,1,1,'2026-12-06'), (20,2,'Tool Two',1,2,1,'2026-12-08');
INSERT INTO rule_changes
    (id, revision_id, source_key, sort_order, display_name, item_kind, change_type)
VALUES (101,10,'a',1,'Rule A','rule','new'),
       (201,20,'a',1,'Rule A','rule','modified'),
       (202,20,'b',2,'Rule B','der','new'),
       (203,20,'c',3,'Rule C','mtsk','removed');
INSERT INTO change_sides (change_id, side_code, rule_name, body)
VALUES (101,'new','Rule A','Length >= 5.9'),
       (201,'old','Rule A','Length >= 5.9'), (201,'new','Rule A','Length >= 0.04'),
       (202,'new','Rule B','Width < 2'), (203,'old','Rule C','Ring');
INSERT INTO tool_work (id, revision_id, change_id, tool_id, second_state)
VALUES (11,10,101,1,'none'), (12,10,101,2,'none'),
       (21,20,201,1,'required'), (22,20,201,2,'required'),
       (23,20,202,1,'none'), (24,20,202,2,'none'),
       (25,20,203,1,'none'), (26,20,203,2,'none');
INSERT INTO owner_work (work_id, owner_no, status_code)
VALUES (11,1,0), (12,1,0), (21,1,1), (21,2,2), (22,1,0), (22,2,0),
       (23,1,0), (24,1,0), (25,1,0), (26,1,0);

-- Expected (revision, changes, tools per change summed, owner positions, reviews, checked):
-- (10,1,2,2,2,0) and (20,3,6,8,6,0). Never count reviews after expanding owners.
SELECT r.id, c.change_count, w.work_count, o.owner_count, w.review_count, w.checked_count
FROM revisions r
JOIN (SELECT revision_id, COUNT(*) AS change_count FROM rule_changes GROUP BY revision_id) c
    ON c.revision_id = r.id
JOIN (SELECT revision_id, COUNT(*) AS work_count, COUNT(reviewed) AS review_count,
             SUM(reviewed) AS checked_count FROM tool_work GROUP BY revision_id) w
    ON w.revision_id = r.id
JOIN (SELECT tw.revision_id, COUNT(*) AS owner_count FROM tool_work tw
      JOIN owner_work ow ON ow.work_id = tw.id GROUP BY tw.revision_id) o
    ON o.revision_id = r.id
ORDER BY r.id;

-- Expected no rows. Detect missing tool work or incorrect owner counts.
SELECT c.id, rt.tool_id
FROM rule_changes c
JOIN revision_tools rt ON rt.revision_id = c.revision_id
LEFT JOIN tool_work w ON w.change_id = c.id AND w.tool_id = rt.tool_id
LEFT JOIN owner_work o ON o.work_id = w.id
GROUP BY c.id, rt.tool_id, rt.allow_second, w.id, w.second_state
HAVING w.id IS NULL OR MIN(o.owner_no) IS NULL OR MIN(o.owner_no) <> 1
    OR (w.second_state = 'required' AND COUNT(o.owner_no) <> 2)
    OR (w.second_state = 'none' AND COUNT(o.owner_no) <> 1)
    OR (rt.allow_second = 0 AND COUNT(o.owner_no) > 1);

-- Expected (1,1,1), (1,2,2), (2,1,0), (2,2,0).
SELECT w.tool_id, o.owner_no, o.status_code
FROM tool_work w JOIN owner_work o ON o.work_id = w.id
WHERE w.change_id = 201
ORDER BY w.tool_id, o.owner_no;

ROLLBACK;

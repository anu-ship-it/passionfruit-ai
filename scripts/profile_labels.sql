-- Label profiling: run in any SQL client against the live DB (read-only).
-- Column names below are assumed to mirror the output format; adjust after
-- `select * ... limit 5` shows the real ones.

-- 0. What do the label tables actually look like?
select * from train_labels.t3_message_labels limit 10;
select * from train_labels.t3_call_commitments limit 10;
select * from train_labels.t4_report_labels limit 10;

-- 1. Distributions: is any label heavily skewed (a lazy baseline already scores well)?
select ask_type, count(*) from train_labels.t3_message_labels group by 1 order by 2 desc;
select in_sow, count(*) from train_labels.t3_message_labels group by 1 order by 2 desc;
select urgent, count(*) from train_labels.t3_message_labels group by 1;
select ask_type, in_sow, count(*) from train_labels.t3_message_labels group by 1, 2 order by 1, 3 desc;  -- which types are always n/a?

-- 2. How are messages split? (ask_no > 1)
select m.msg_id, m.text, l.ask_no, l.ask_type
from train_labels.t3_message_labels l join t3_intake.messages m using (msg_id)
where l.msg_id in (select msg_id from train_labels.t3_message_labels where ask_no > 1)
order by l.msg_id, l.ask_no limit 60;

-- 3. Duplicates: which messages point at a task, and what is that task's status/client?
select l.msg_id, l.duplicate_of_task, t.title, t.status, t.client_id, m.client_id as msg_client, m.text
from train_labels.t3_message_labels l
join t3_intake.messages m using (msg_id)
left join t3_intake.existing_tasks t on t.task_id::text = l.duplicate_of_task::text
where l.duplicate_of_task is not null limit 40;
select status, count(*) from t3_intake.existing_tasks group by 1;   -- confirm CLOSED_STATUSES in config.py

-- 4. Urgent: what do urgent=true messages look like?
select m.text, l.ask_type, l.due_date
from train_labels.t3_message_labels l join t3_intake.messages m using (msg_id)
where l.urgent::text in ('true', 't') limit 40;

-- 5. Timezones: does sent_at carry one?
select sent_at, pg_typeof(sent_at) from t3_intake.messages limit 5;

-- 6. Task 4: labelled issues and how many reports each has
select issue_id, issue_title, issue_type, count(*) as reports
from train_labels.t4_report_labels group by 1, 2, 3 order by 4 desc;
select report_id, count(*) from train_labels.t4_report_labels group by 1 having count(*) > 1;  -- multi-issue reports

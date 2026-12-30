WITH
c AS (SELECT value->>0 id,value->>1 ord,value->>2 owed,value->>3 due,
 value->>4 src,value->>5 authority FROM json_each(:doc,'$.cases')),
e AS (SELECT DISTINCT value->>0 seq,value->>1 kind,value->>2 claim,value->>3 arg,
 value->>4 scope,value->>5 tx,value->>6 currency,value->>7 cents,value->>8 rev,value->>9 state
 FROM json_each(:doc,'$.events')),
r AS (SELECT *,row_number() OVER(PARTITION BY scope,tx ORDER BY rev DESC) pos,
 max(state='success') OVER w won,max(state='failure') OVER w lost,
 max(state='pending') OVER w waiting
 FROM e WHERE kind='receipt'
 WINDOW w AS (PARTITION BY scope,tx ORDER BY rev ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)),
last_receipt AS (SELECT *,
 (coalesce(won,0) AND state!='success') OR (coalesce(lost,0) AND state!='failure')
 OR (coalesce(waiting,0) AND state='unknown')
 OR EXISTS(SELECT 1 FROM r old WHERE old.scope=r.scope AND old.tx=r.tx AND
 ((old.won AND old.state!='success') OR (old.lost AND old.state!='failure') OR (old.waiting AND old.state='unknown'))) bad,
 claim=0 ambiguous,
 scope!='north' OR currency!='CAD' mismatch FROM r WHERE pos=1),
tot AS (SELECT c.*,max(bad) conflict,max(ambiguous) shared,max(mismatch) wrong,
 sum(CASE WHEN state='success' AND NOT (bad OR ambiguous OR mismatch) THEN cents ELSE 0 END) paid,
 sum(CASE WHEN state='pending' AND NOT (bad OR ambiguous OR mismatch) THEN cents ELSE 0 END) pending,
 max(state='unknown') missing,max(state='failure') failed
 FROM c LEFT JOIN last_receipt ON claim=id OR (claim=0 AND arg=ord) GROUP BY id)
SELECT id,CASE WHEN conflict THEN 'conflict' WHEN shared THEN 'ambiguous' WHEN wrong THEN 'mismatch'
 WHEN paid>owed THEN 'over' WHEN src!='fresh' THEN 'sources' WHEN missing THEN 'trace'
 WHEN pending>0 THEN 'pending' WHEN paid=owed THEN 'closed' WHEN failed THEN 'failed'
 WHEN paid>0 THEN 'partial' ELSE 'open' END status,
 paid,pending,coalesce((SELECT arg FROM e WHERE claim=id AND kind='accept' ORDER BY seq DESC LIMIT 1),'Lead') owner,
 coalesce((SELECT max(claim) FROM e WHERE kind='tick'),0)>=due late,authority,
 (SELECT CASE WHEN kind='offer' THEN arg END FROM e WHERE claim=id AND kind IN ('offer','accept','decline') ORDER BY seq DESC LIMIT 1) offer
 FROM tot
 WHERE NOT EXISTS (SELECT 1 FROM e WHERE kind='receipt' GROUP BY scope,tx HAVING min(claim)!=max(claim))
 ORDER BY id;
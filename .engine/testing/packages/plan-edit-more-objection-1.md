# Objection package: plan-edit-more — one page test pins a body another sealed slice widens

1. src/mamamemory/web/plan_edit_more_page_contract.test.js::seam4_pressed_no_gives_a_new_live_pair_after_the_proposal_and_its_yes_confirms_with_the_fingerprint
   - Line: `assert.deepEqual(confirm[0].body, { plan_id: "p-1", fingerprint: "f-1" });`
   - Actual: `{ plan_id: "p-1", fingerprint: "f-1", shown: [] }`.
   - Why: every button press of the page goes through `pressed`, which sends `withShown(body, cards)` — the sealed
     contract of redraw-all (`.engine/slices/redraw-all.md:109`: «`/api/plan/confirm` передає `_answer` `shown` з тіла
     й `calendar` (як `/api/message`) — «так» під планом перемальовує показані картки»; Seam 3 :179). The original
     «так» of a proposal sends `shown` the same way today. The plan-edit-more contract says the revived «так» is built
     by «тими самими `yesButton(lastProposal.reply)`» and posts «`/api/plan/confirm` з `fingerprint` пропозиції» — it
     names `plan_id` and `fingerprint`, not that nothing else is in the body.
   - Asked: compare `plan_id` and `fingerprint` of the body (and, if the tester wants, that `shown` is the page's
     `shownOf(cards)`), not the whole body. Every other check of the test stands.

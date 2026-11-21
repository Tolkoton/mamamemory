# 796 — Брак тесту (overseer): A test of scripts/eval_run.py::_git on a temporary git repo. A change only under .engine/ or tasks/ gives dirty False. A change under src/ or to evals/*.jsonl gives True. A new file under evals/local/

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-of-scripts-eval-run-py-git-on-a-temporary-git-repo-a-90fece19

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261121T100710Z-a71be2`) і знайшов брак тесту: _git calling `git status --porcelain` with no pathspec passes all 1836 tests, because every test injects git_says(). On this project's tree (.engine journals and tasks always modified), every real run would then be -dirty. No base would ever form, regressions would never be reported, and a fully judged run would exit 0 forever. The one-off smoke would catch it once, but no test guards Q3's scoping afterwards. Де: `tests/ (a new test of the script's _git, e.g. tests/test_eval_run_script.py)`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-21T10:12:58Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A test of scripts/eval_run.py::_git on a temporary git repo. A change only under .engine/ or tasks/ gives dirty False. A change under src/ or to evals/*.jsonl gives True. A new file under evals/local/ (gitignored) gives False. The commit is `git rev-parse HEAD`.»: тест червоніє на тому, що описано вище (_git calling `git status --porcelain` with no pathspec passes all 1836 tests, because every test injects git_says(). On this project's tree (.engine journals and tasks always modified), every real run would then be -dirty. No base would ever form, regressions would never be reported, and a fully judged run would exit 0 forever. The one-off smoke would catch it once, but no test guards Q3's scoping afterwards.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

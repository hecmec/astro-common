"""Build the daily scheduled-task prompts from one shared text.

The repositories are expected next to astro-common (../alternative-web, ../anglais-gratuit, ../bonetgratuit, ../simplygoodfood).

    python3 scheduled-tasks/build.py            write docs/scheduled-task.md in each repository
    python3 scheduled-tasks/build.py --check    only compare: exit 1 if a docs file differs from the generated text
    python3 scheduled-tasks/build.py --print <site>   print one prompt (alt-web, anglais-gratuit, bonetgratuit, simplygoodfood), to paste into the task

Changing a docs file changes nothing on claude.ai: update the scheduled task with the new prompt too.
"""
import pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent

MARK = "<!-- prompt: everything below this line is the scheduled task's prompt, word for word -->"

SITES = {
    "alt-web": dict(
        path="alternative-web",
        repo="alternative-web",
        trigger="trig_01TxbNE3wxUT2cnLDEj6Rxho",
        name="alt-web daily rewrite",
        cron="7 8 * * *",
        when="every day at 08:07 UTC (09:07 Paris in winter, 10:07 in summer)",
    ),
    "anglais-gratuit": dict(
        path="anglais-gratuit",
        repo="anglais-gratuit",
        trigger="trig_01QztFkATQdewUGS5SWkgMDi",
        name="anglais-gratuit daily rewrite",
        cron="7 7 * * *",
        when="every day at 07:07 UTC (08:07 Paris in winter, 09:07 in summer)",
    ),
    "bonetgratuit": dict(
        path="bonetgratuit",
        repo="bon-et-gratuit",
        trigger="trig_01PfZPgbH9ow3tQzJeWGJnrR",
        name="bonetgratuit daily rewrite",
        cron="0 6 * * *",
        when="every day at 06:00 UTC (07:00 Paris in winter, 08:00 in summer)",
    ),
    "simplygoodfood": dict(
        path="simplygoodfood",
        repo="simplygoodfood",
        trigger="trig_018qUoMJQjECaYM93ef4Qcvf",
        name="simplygoodfood daily recipe",
        cron="CRON_TZ=Europe/Paris 7 10 * * *",
        when="every day at 10:07 Paris time",
    ),
}

# ---------------------------------------------------------------- shared text

RULES = """Rules:
- All work is based on `develop`. `main` changes only through step 0's "Daily rewrites to main" pull request, which carries the daily commits and nothing else. Never push to `main`. The only direct push to `develop` is step 0d's sync, which merges `main` into `develop` and changes no file. Never force-push `develop` or `main`.
- GitHub: use `gh api` REST calls only. `gh pr ...` commands go through GraphQL, which this environment blocks. The repository is `hecmec/{repo}`:
  - open pull requests: `gh api 'repos/hecmec/{repo}/pulls?state=open' --jq '.[] | [.number,.title,.head.ref,.base.ref,.created_at] | @tsv'`
  - can it be merged: `gh api repos/hecmec/{repo}/pulls/<n> --jq '[.mergeable,.mergeable_state] | @tsv'`
  - create: `gh api repos/hecmec/{repo}/pulls -f title='<title>' -f head=<branch> -f base=<base> -f body='<body>' --jq .html_url`
  - squash-merge: `gh api -X PUT repos/hecmec/{repo}/pulls/<n>/merge -f merge_method=squash --jq .sha`
  - comment: `gh api repos/hecmec/{repo}/issues/<n>/comments -f body='<text>'`
- "Notify" means: send a push notification starting with "{site}: ", if you can.
"""

STEP0_HEAD = """0. Merge the previous day's work. Run `git fetch origin`. If an open pull request titled "Daily rewrites" (head `daily-rewrites`, base `develop`) was created more than 20 hours ago:
   a. If GitHub says it can't be merged, don't merge it: report why, notify "the Daily rewrites pull request can't be merged: <reason>", and go to step 1.
   b. Squash-merge it into `develop`. `<sha>` is the commit this adds to `develop`.
"""

STEP0C_PLAIN = """   c. Carry only that commit to `main`: `git fetch origin`, `git checkout -B daily-rewrites-main origin/main`, `git cherry-pick <sha>`. On conflicts, run `git cherry-pick --abort`, report the files, notify, and go to step e. Otherwise `git push --force-with-lease origin daily-rewrites-main`, create a pull request titled "Daily rewrites to main" (head `daily-rewrites-main`, base `main`) whose body lists the pages, and squash-merge it. If that merge fails, leave it open, report why and notify. Never open a pull request from `develop` into `main`.
"""

STEP0C_ALTWEB = """   c. Carry only that commit to `main`: `git fetch origin`, `git checkout -B daily-rewrites-main origin/main`, `git cherry-pick --no-commit <sha>`. The candidate list never goes to `main` this way, conflict or not: if `git cat-file -e origin/main:src/content/candidate-list.md` succeeds, run `git checkout origin/main -- src/content/candidate-list.md`, otherwise `git rm -q -f --cached --ignore-unmatch src/content/candidate-list.md && rm -f src/content/candidate-list.md`. If other files still conflict (`git diff --name-only --diff-filter=U`), run `git cherry-pick --abort`, report the files, notify, and go to step e. If nothing is left staged (`git diff --cached --quiet`), run `git reset --hard origin/main` and go to step d. Otherwise `git commit -C <sha>`, `git push --force-with-lease origin daily-rewrites-main`, create a pull request titled "Daily rewrites to main" (head `daily-rewrites-main`, base `main`) whose body lists the pages, and squash-merge it. New pages arrive on `main` as drafts, which the production build leaves out. If that merge fails, leave it open, report why and notify. Never open a pull request from `develop` into `main`.
"""

STEP0_TAIL_TO_2 = """   d. Keep `develop` containing `main`: `git fetch origin`. If `origin/main` has commits that `origin/develop` lacks, run `git checkout -B develop origin/develop && git merge --no-edit origin/main`. Push it (`git push origin develop`) only if the merge had no conflicts and `git diff --stat origin/develop HEAD` prints nothing. Otherwise undo it (`git merge --abort` or `git reset --hard origin/develop`), report why and notify "develop can't take in main: <reason>".
   e. Run `git fetch origin`.
1. Branch. If a "Daily rewrites" pull request is still open: `git checkout -B daily-rewrites origin/daily-rewrites && git merge --no-edit origin/develop` (on conflicts: `git merge --abort`, stop, and report the files). If none is open: `git checkout -B daily-rewrites origin/develop`, so already-merged pages don't come back; you will force-push in step 4.
2. Setup: `npx -y pnpm install --frozen-lockfile`. If it fails with a 403 on `hecmec/astro-common` (the private package `@babelcoach/astro-comments`), install from a local copy: take the ref after `#` in that entry of `package.json` (e.g. `comments-v1.1.0`); use the `astro-common` checkout attached to this session (a folder next to this repo) after `git fetch --tags && git checkout <ref>` in it, or else `git clone --depth 1 --branch <ref> https://github.com/hecmec/astro-common ../astro-common`. Point the entry at `file:<absolute path to astro-common>/packages/astro-comments`, run `npx -y pnpm install --no-frozen-lockfile`, then `git checkout -- package.json pnpm-lock.yaml`. Never commit either file, and mention the workaround in the report. If this fails too, stop and report it. {browser}
"""

STEP4_TAIL_TO_END = """   Every commit message ends with a blank line and `Co-Authored-By: Claude <noreply@anthropic.com>`. Then push `daily-rewrites` (`git push --force-with-lease origin daily-rewrites` if step 1 started fresh, else `git push origin daily-rewrites`). Never push this work to `develop` or `main`.
5. Pull request: if no "Daily rewrites" pull request is open, create it (head `daily-rewrites`, base `develop`, never `main`) with a body listing `git log --oneline origin/develop..daily-rewrites`; otherwise add today's report to it as a comment. If you can't, say so in the report.
6. {done}
7. Clean up: if this run made no commit in step 4, run `git checkout -q --detach origin/develop && git branch -D daily-rewrites`, so commits already on `develop` aren't reported as unpushed. If the end-of-run check still says commits are unpushed, don't push them: check they are on `origin/develop` and say so.
8. End with a short report: what step 0 merged and whether step 0d synced `develop`, with the pull request links (or why nothing was merged); {report}; then the "Daily rewrites" pull request link.
"""

STEP0C_SGF = STEP0C_PLAIN.replace(
    " If that merge fails,",
    " New recipes arrive on `main` as drafts, which the production build leaves out. If that merge fails,",
)

CANDIDATES = (
    "awk '/^## Recipes/{f=1;next} /^## /{f=0} /<!--/{c=1} /-->/{c=0;next} f && !c && /^- /' "
    "src/content/candidate-list.md | wc -l"
)

# ---------------------------------------------------------------- per site

PARTS = {
    "alt-web": dict(
        intro="Daily task on Alt Web, alternating by day: rewrite one alternative page, or add one new alternative page as a draft, each with its French and German translations. Work unattended: never wait for an answer.",
        step0c=STEP0C_ALTWEB,
        browser="For screenshots, or if a website can only be read with a browser, also run `npx playwright install chromium` once.",
        task="""3. Run `node scripts/daily-task.mjs`. Its `task` says what to do today: `new-page` on even days, `rewrite` on odd days, the other one when today's queue is empty, `done` when both are empty.
   - `rewrite`: run the daily-rewrite skill (.claude/skills/daily-rewrite/SKILL.md). It picks the next page with `node scripts/next-rewrite.mjs --json` and rewrites it with the alternative-text skill, with the French and German translations.
   - `new-page`: run the new-alternative-page skill (.claude/skills/new-alternative-page/SKILL.md). It takes the next candidate with `node scripts/next-candidate.mjs --json`, rejects at most three that are already on the site, gone or don't fit, writes the page with existing tags only, the text, the translations and the screenshots, and removes the candidate's line. The new page stays `status: draft`: never publish it.
   - Either way, run the `humanizer` skill (.claude/skills/humanizer/SKILL.md; read the whole file if the Skill tool can't load it) as a separate pass over the new English text, in file mode, even if the page already has `humanized: humanizer`. Don't just apply its rules from memory. Then rerun `node scripts/text-stats.mjs <id>` and evaluate the final text.
""",
        commit="""4. Commit, only if `npx -y pnpm test` passes, only these files:
   - after a rewrite: `src/content/items/<id>.md`, `src/content/items/fr/<id>.md`, `src/content/items/de/<id>.md` and `data/ai-evaluations.yaml`, message `Daily rewrite: <id>`;
   - after a new page: those four files, `src/content/candidate-list.md` and the screenshots that exist (`public/assets/images/thumbnails/<id>.jpg`, `public/assets/images/full/<id>-*.jpg`), message `Daily new page: <id> (draft)`;
   - if candidates were only rejected: `src/content/candidate-list.md`, message `Daily candidates: rejected <names>`.
""",
        done='If `daily-task.mjs` says `done`: notify "all pages are rewritten and the candidate list is empty. Merge the Daily rewrites pull request into develop, then add candidates or delete the daily task.", disable this scheduled task ({trigger}) if you have a tool for it, and commit nothing.',
        report="today's task; for a rewrite: the page and why it was picked, sources and whether the website could be read, the humanizer's main changes, rating, source and status set, suggestions, pages left; for a new page: the candidate and any rejected ones with reasons, id, categories, kind, region, tags, the three scores with their reasons, sources, the humanizer's main changes, rating, screenshots kept, candidates left, and a reminder that it is a draft to check before publishing",
    ),
    "anglais-gratuit": dict(
        intro="Daily rewrite of one anglais-gratuit resource page. Work unattended: never wait for an answer.",
        step0c=STEP0C_PLAIN,
        browser="If a website can only be read with a browser, also run `npx playwright install chromium` once.",
        task="""3. Run the daily-rewrite skill (.claude/skills/daily-rewrite/SKILL.md): it picks the next page with `node scripts/next-rewrite.mjs --json` and rewrites it with the write-resource-text skill.
""",
        commit="""4. Commit, only if `npx -y pnpm test` passes, only the page and `data/ai-evaluations.yaml`, message `Daily rewrite: <id> (<length>)`.
""",
        done='If `next-rewrite.mjs` returns no page: notify "all old pages are rewritten. Merge the Daily rewrites pull request into develop and delete the daily task.", disable this scheduled task ({trigger}) if you have a tool for it, and commit nothing.',
        report="the skill's report (page, cost, length, sources and whether the resource's website could be read, rating, pages left)",
    ),
    "bonetgratuit": dict(
        intro="Daily rewrite of one bonetgratuit (Bon et gratuit) resource page. Work unattended: never wait for an answer.",
        step0c=STEP0C_PLAIN,
        browser="If a website can only be read with a browser, also run `npx playwright install chromium` once.",
        task="""3. Run the daily-rewrite skill (.claude/skills/daily-rewrite/SKILL.md): it picks the next page with `node scripts/next-rewrite.mjs --json` and rewrites it with the resource-text skill.
   - At step 6 of the resource-text skill, run the `jpe-humanizer` skill (.claude/skills/jpe-humanizer/SKILL.md; read the whole file if the Skill tool can't load it) as a separate pass over the written text, in file mode. Don't just apply its rules from memory. Set `humanized: jpe-humanizer` only after that pass, then rerun `node scripts/text-stats.mjs <id>` and evaluate the final text.
""",
        commit="""4. Commit, only if `npx -y pnpm test` passes, only the page and `data/ai-evaluations.yaml`, message `Daily rewrite: <id> (<length>)`.
""",
        done='If `next-rewrite.mjs` returns no page: notify "all pages are rewritten. Merge the Daily rewrites pull request into develop and delete the daily task.", disable this scheduled task ({trigger}) if you have a tool for it, and commit nothing.',
        report="the skill's report (page, cost, length, sources and whether the resource's website could be read, the humanizer's main changes, rating, pages left)",
    ),
    "simplygoodfood": dict(
        intro="Daily task on Simply Good Food, alternating by day: add one new recipe as a draft, with photos, or rewrite one existing recipe, each with its French and German translations. Work unattended: never wait for an answer.",
        step0c=STEP0C_SGF,
        browser="If a source can only be read with a browser, also run `npx playwright install chromium` once.",
        task="""3. Choose today's task. `node -e "console.log(Math.floor(Date.now()/86400000)%2===0?'new-recipe':'rewrite')"` gives the planned one: `new-recipe` on even days (days since 1970-01-01, UTC), `rewrite` on odd days. Today's queues: `node scripts/next-rewrite.mjs --json` (`"id": null` means no page is left to rewrite) and `""" + CANDIDATES + """` (the number of candidates under `## Recipes`). When the planned task's queue is empty, do the other one; when both are empty, today's task is `done` (step 6).
   - `rewrite`: run the daily-rewrite skill (.claude/skills/daily-rewrite/SKILL.md). It picks the next page with `node scripts/next-rewrite.mjs --json` and rewrites it with the recipe-text skill, with the French and German translations.
   - `new-recipe`: run the new-recipe-page skill (.claude/skills/new-recipe-page/SKILL.md) without a topic. It takes the first candidate under `## Recipes` of `src/content/candidate-list.md`, writes the page with the recipe-text skill (French and German included), adds the photos with the recipe-images skill, deletes the candidate's line and checks the draft with `node scripts/check-draft.mjs <id>`. Move at most three candidates to `## Rejected` (already on the site, or the source page is gone, a stub or has no quantities), with the reason and today's date; after three, stop the new recipe and commit only the candidate list. The recipe stays `status: draft`: never publish it.
     - Photos: Pixabay needs `PIXABAY_API_KEY`. If the environment has it, run `printf 'PIXABAY_API_KEY=%s\\n' "$PIXABAY_API_KEY" > .env` and follow the recipe-images skill as written. Otherwise skip Pixabay and take the photos from Wikimedia Commons only (`scripts/commons-photo.mjs`), and to remove a wrong one run `PIXABAY_API_KEY=none node scripts/fetch-images.mjs --reject <id>-<N> --no-refill` (no `--env-file`). `.env` is git-ignored: never commit it. Look at every photo before keeping it. No fitting photo is fine for a draft: the page keeps the category icon.
   - Either way, run the `humanizer` skill (.claude/skills/humanizer/SKILL.md; read the whole file if the Skill tool can't load it) as a separate pass over the new English text, in file mode, even if the page already has `humanized: humanizer`. Don't just apply its rules from memory. Then rerun `node scripts/text-stats.mjs <id>` and evaluate the final text.
""",
        commit="""4. Commit, only if `npx -y pnpm check` and `npx -y pnpm test` pass, only these files:
   - after a rewrite: `src/content/items/<id>.md`, `src/content/items/fr/<id>.md`, `src/content/items/de/<id>.md` and `data/ai-evaluations.yaml`, message `Daily rewrite: <id>`;
   - after a new recipe: those four files, `src/content/candidate-list.md`, the photos that exist (`public/assets/images/food/<id>-*.jpg`, `public/assets/images/thumbnails/<id>.jpg`), `data/image-credits.yaml` and `data/image-rejected.yaml` if they changed, and `src/content/tags.yaml` and `src/content/tag-names.yaml` if the recipe added tags, message `Daily new recipe: <id> (draft)`;
   - if candidates were only rejected: `src/content/candidate-list.md`, message `Daily candidates: rejected <names>`.
   Check `git status --short` before committing: nothing else, and never `.env`.
""",
        done='If today\'s task is `done`: notify "all recipes are rewritten and the candidate list is empty. Merge the Daily rewrites pull request into develop, then add candidates or delete the daily task.", disable this scheduled task ({trigger}) if you have a tool for it, and commit nothing.',
        report="today's task; for a rewrite: the daily-rewrite skill's report (page and diet, sources, rating and flags, source set, suggestions, pages left); for a new recipe: the candidate and any rejected ones with reasons, id, diet, price, difficulty, new tags, sources, the humanizer's main changes, rating, the photos kept and their source (Pixabay or Commons only), the check-draft result, candidates left, and a reminder that it is a draft to check before publishing",
    ),
}


def prompt(site):
    s, p = SITES[site], PARTS[site]
    return (
        p["intro"] + "\n\n"
        + RULES.format(repo=s["repo"], site=site) + "\n"
        + STEP0_HEAD
        + p["step0c"]
        + STEP0_TAIL_TO_2.format(browser=p["browser"])
        + p["task"]
        + p["commit"]
        + STEP4_TAIL_TO_END.format(done=p["done"].format(trigger=s["trigger"]), report=p["report"])
    ).rstrip() + "\n"


HEADER = """# Scheduled task: {name}

The cloud scheduled task (claude.ai routine) that does this site's daily work. This file is a copy for reading and tracking: the live version is on claude.ai, and changing this file changes nothing until the task is updated with it.

- Task: [{trigger}](https://claude.ai/code/routines/{trigger})
- Schedule: `{cron}`, {when}
- Model: claude-sonnet-5-5
- Repositories: `hecmec/{repo}`, `hecmec/astro-common` (for the comments package)
- Connectors: none
- Tools: Bash, Read, Write, Edit, Glob, Grep, WebFetch, WebSearch, Skill, TodoWrite

The daily tasks (alt-web, anglais-gratuit, bonetgratuit, simplygoodfood) share the same text for the rules and steps 0–2 and 4–8; only the introduction, step 0c (alt-web keeps the candidate list off `main`), step 3, the commit list, step 6 and the report differ. This file is generated by `astro-common/scheduled-tasks/build.py`: change the prompt there, not here.

{mark}

"""

def main(args):
    if args[:1] == ["--print"]:
        sys.stdout.write(prompt(args[1]))
        return 0
    check = args[:1] == ["--check"]
    differ = 0
    for site, s in SITES.items():
        text = prompt(site)
        doc = ROOT / s["path"] / "docs" / "scheduled-task.md"
        want = HEADER.format(mark=MARK, **s) + text
        if check:
            same = doc.exists() and doc.read_text() == want
            differ += not same
            print(site, "ok" if same else "DIFFERS", doc)
        else:
            doc.write_text(want)
            print(site, len(text), "chars ->", doc)
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

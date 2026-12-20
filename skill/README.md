# 스킬 위치

이 과제의 스킬은 아래에 있다.

    .claude/skills/organic-synthesis-final-report/

**이 자리에 두는 까닭.** opencode 와 Claude Code 가 따로 설정하지 않아도 이
자리를 읽는다. opencode 에서 `$` 로 스킬을 찾으면 `SKILL.md` 의 frontmatter 에
적힌 `name` 과 `description` 으로 뜬다. 폴더를 옮기면 `$` 검색에 뜨지 않으므로
옮기지 않는다.

    .claude/skills/organic-synthesis-final-report/
    ├── SKILL.md                      스킬 본문. 어떤 차례로 쓰는지
    └── references/
        ├── report_template.md        절 차례와 그림 자리
        ├── report_outline.md         절마다 무엇을 쓸지
        ├── keywords.md               쓸 낱말. 이름과 수의 이름
        ├── predicates.md             쓸 서술어. 방향이 있는 말
        ├── style.md                  문체. 쓰지 않는 말 표
        ├── facts.json                쓸 수 있는 숫자 전부
        ├── pipeline.md               무엇을 왜 어떤 차례로 돌렸는지
        └── generation_settings.json  생성 설정

`keywords.md` 와 `predicates.md` 는 손으로 적지 않는다.
`scripts/make_reference_sheets.py` 가 `facts.json` 에서 뽑는다.

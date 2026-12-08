## Summary / 变更说明

<!-- Briefly describe what this PR does and why. -->

## Type of Change / 变更类型

- [ ] `feat` — New feature / 新功能
- [ ] `fix` — Bug fix / 修复问题
- [ ] `docs` — Documentation / 文档更新
- [ ] `refactor` — Refactoring / 代码重构
- [ ] `build` / `ci` / `chore` — Packaging, CI, or maintenance

## Checklist / 提交前检查

- [ ] PR title follows [Conventional Commits](https://www.conventionalcommits.org/) in English (e.g. `feat(strip): ...`)
- [ ] `python -m compileall -q src packaging tests` passes
- [ ] `PYTHONPATH=src QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v` passes
- [ ] No third-party copyrighted sprite assets, API keys, or local `data/` files are included

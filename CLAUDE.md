# AI Opportunity Radar — Claude Code Guide

本项目采用 `openSDD` V5 进行规格驱动演进。修改 `backend/` 或 `frontend/` 受管代码前，必须先更新或关联 `SDD/01-specs/` 下的规格与 AC、编写 `SDD/02-plans/` 测试设计，并通过 `.sdd/framework/runtime/cli.mjs` 完成 `prepare` -> `bind` -> `verify` -> `validate` 闭环。

<!-- opensdd:begin -->
Read .sdd/config.json, then read rules/core.md under its frameworkDir before development. Follow docs/runtime.md for task evidence/session binding and docs/hosts.md for the selected host. Read-only investigation is allowed before specification preparation.
<!-- opensdd:end -->

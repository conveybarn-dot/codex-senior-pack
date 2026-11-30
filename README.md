![Codex 老手包](assets/banner.png)

# Codex 老手包（codex-senior-pack）

让 Codex 写代码像一个干了十年的老手工程师，而不是一个处处小心、什么都想写全的新手。
规则只有几十行，但每一条都有真实的检查兜底：注释太多、改动太大，提交时会被拦住。

> English summary: A Codex-specific pack that makes Codex code like a seasoned senior engineer — short senior rules in `AGENTS.md`, low-verbosity config, and real enforcement scripts (diff checks, pre-edit snapshots, git hooks) instead of prompt words alone.

## 它解决什么问题

Codex 默认的样子很像一个“标准学生”：每行代码都加注释解释在干什么、简单功能写出四五个抽象层、没提的需求也顺手做了、每做一步都要请示、最后汇报写成小作文。模型本身不差，差的是工作方式没人给它立规矩。

这个包立三条规矩：**改动要小、注释只写为什么、跑通了才算做完**。并且不只停留在嘴上——附带的脚本会真的去量 diff、真的在提交前拦人。

> English summary: Codex by default over-comments, over-engineers, over-asks and over-reports. This pack sets senior working rules and enforces them with real checks.

## 快速安装

```bash
# 1. 下载或克隆本仓库
git clone https://github.com/conveybarn-dot/codex-senior-pack.git
cd codex-senior-pack

# 2. 先看看它会做什么（什么都不改）
python3 install.py --target /你的项目目录 --dry-run

# 3. 正式安装
python3 install.py --target /你的项目目录
```

安装会做四件事：

1. 给目标项目装老手版 `AGENTS.md`（已有文件不会被覆盖，规则追加到末尾）；
2. 把配置片段合并进 `~/.codex/config.toml`（先备份原文件）；
3. 把检查脚本装进目标项目的 `.codex-senior/scripts/`；
4. 装 Codex 钩子（`.codex/hooks.json`）和 git pre-commit 钩子。

装完之后，在 Codex 里跑 `/hooks` 检查并信任新钩子，然后正常干活就行。

> English summary: Clone, dry-run with `install.py --dry-run`, then install. It adds the senior `AGENTS.md`, merges config into `~/.codex/config.toml` (with backup), installs check scripts and hooks. Trust the new hooks in Codex with `/hooks`.

## 里面有什么

| 文件 | 作用 |
| --- | --- |
| `install.py` | 一键安装脚本（Python 3.10+，零依赖），支持 `--dry-run`、`--force` |
| `templates/AGENTS-senior.md` | 老手工程师指令模板，中文，不到 150 行 |
| `templates/config-snippet.toml` | Codex 配置片段：低啰嗦度、简要推理摘要 |
| `scripts/check_diff.py` | 检查 diff：新增行数、注释占比、TODO 与调试残留 |
| `scripts/snapshot.py` | 改前快照：存一份当前状态，改坏了能回来 |
| `hooks/hooks.json` | Codex 原生钩子：改前快照 + 回合结束检查 |
| `hooks/pre-commit` | git pre-commit 钩子：提交前拦住超标 diff |
| `examples/` | 学生写法 vs 老手写法的对照例子 |
| `tests/test_smoke.py` | 测试（标准库 unittest，12+ 用例） |

> English summary: Installer, senior `AGENTS.md` template, config snippet, diff checker, snapshot helper, Codex hooks, git pre-commit hook, before/after examples and tests.

## 老手规则（摘要）

完整规则在 `templates/AGENTS-senior.md`，核心就这几条：

- **改动要小**：只改需求要求的地方，每行 diff 对应一个需求；不主动重构、不顺手清理；删代码优先于写代码；能复用就复用，能用标准库就不用新依赖；不写“以防万一”的代码。
- **注释只写为什么**：代码能讲清“做了什么”的地方不写注释；只写“为什么这样写”、容易踩的坑、被外部原因逼出来的奇怪写法。
- **先想再动手**：动手前一两句话说清方案，复杂任务列步骤，步骤里包含怎么验证。
- **自己做决定**：命名、文件位置这种小事自己定；只有需求含糊、动线上数据、多方案代价差很多时才问。
- **跑通了才算做完**：说做完之前必须自己跑测试、跑构建；没跑过的测试不要说跑过了；不知道就去查，不要编。
- **汇报只说四件事**：结果、原因、改动、验证。不写小作文。

> English summary: Minimal diffs, comments explain why (never what), delete before writing, reuse before rewriting, verify with tests before claiming done, report as Result → Cause → Change → Verification.

## 检查是怎么执行的

光靠提示词不够——模型有时候就是不听。所以这个包分了三层：

1. **提醒层（Codex 原生钩子）**：`.codex/hooks.json` 里有两个钩子，都是官方文档里的真实机制。
   `PreToolUse` 在 Codex 改文件前跑一次快照；`Stop` 在每轮结束时跑一次 diff 检查、把结果打出来。
   这两个钩子只提醒、不拦截，而且新钩子要在 Codex 里用 `/hooks` 检查并信任后才会运行。
2. **备份层（快照）**：`scripts/snapshot.py create` 在 git 仓库里用 `git stash create`
   存一份当前状态（只记录、不动你的工作区）；不在仓库里就复制文件。改坏了用
   `snapshot.py restore <编号> --yes` 回来。
3. **拦截层（git 钩子）**：`.git/hooks/pre-commit` 在提交那一刻跑 `check_diff.py`，
   新增行超过 300 行、或注释占比超过 25% 就拒绝提交。这是唯一真正拦得住的检查。
   确实有理由超标时，用 `git commit --no-verify` 跳过这一次。

默认预算：新增行 ≤ 300 行，注释占比 ≤ 25%。不满意可以改：

```bash
python3 scripts/check_diff.py --git --max-added-lines 200 --max-comment-ratio 0.2
```

> English summary: Three layers — Codex hooks advise (snapshot before edits, diff report at turn end), snapshots back up state, and the git pre-commit hook is the only hard gate (default: ≤300 added lines, ≤25% comments).

## Codex 配置说明

配置片段（`templates/config-snippet.toml`）只动两个键，都是官方文档里真实存在的：

- `model_verbosity = "low"`：模型输出啰嗦程度，`low / medium / high`，只对 Responses API 的模型生效。
- `model_reasoning_summary = "concise"`：推理摘要，`auto / concise / detailed / none`，只看简要思路。

另外说明三点：

- **模型名字不写死**：模型几个月就换一波，片段里 `model` 保持注释状态，用 Codex 自己的默认模型，需要时再自己填。
- **AGENTS.md 的加载规则**（官方文档）：Codex 启动时先读全局 `~/.codex/AGENTS.md`（或 `AGENTS.override.md`，两者只读第一个非空的），再从项目根目录一路读到当前目录，每层最多一个文件，拼起来超过 `project_doc_max_bytes`（默认 32 KiB）会被截断。老手包模板刻意写得很短，就是为了不撞这条线。
- **钩子是官方机制**：Codex 原生支持 `hooks.json`（用户级 `~/.codex/hooks.json` 或受信任项目的 `.codex/hooks.json`，也可以写在 `config.toml` 的 `[hooks]` 里），默认开启；新钩子或改过的钩子要信任后才运行。

参考文档（2026-11-29 核实）：

- AGENTS.md 指南：https://developers.openai.com/codex/guides/agents-md
- 配置参考：https://developers.openai.com/codex/config-reference
- 钩子文档：https://developers.openai.com/codex/hooks

> English summary: Only two real config keys are set (`model_verbosity = "low"`, `model_reasoning_summary = "concise"`). No model name is hard-coded. The `AGENTS.md` loading rules and hooks mechanism follow the official Codex docs linked above.

## 诚实说明：这个包能做什么、不能做什么

- **提示词本身很弱**：规则写进 AGENTS.md 只是“要求”，模型偶尔还是会不听。真正兜底的是 pre-commit 钩子量的数字，不是那几行字。
- **检查是启发式的**：`check_diff.py` 按注释标记（`#`、`//`、`/* */`）数注释行，分不出“这条注释有没有必要”；它能发现注释太多，但判断不了哪条该留。
- **钩子只能提醒**：Codex 的 `Stop` 钩子跑完只会把检查结果打出来，拦不住模型继续干活；拦提交的只有 git 钩子。
- **快照依赖 git**：在仓库里用 `git stash create`，不在仓库里是复制文件；恢复操作会覆盖工作区文件，所以必须加 `--yes`。
- **配置项随版本变**：Codex 的配置键和钩子事件在快速演进，`model_verbosity` 只对部分模型生效；如果某天某个键失效了，请以官方文档为准，欢迎提 issue。
- **不碰你的模型账号**：这个包不改模型、不接别的模型服务、不读你的密钥。

> English summary: Prompt rules are weak — the pre-commit hook's numbers are the real backstop. The checker is heuristic, Codex hooks only advise, snapshots need git (or file copy otherwise), and config keys evolve with Codex versions.

## 和 Ponytail 的区别

Ponytail 是一个很受欢迎的开源 Agent Skill（据公开报道约 9 万 star），理念是让 AI 像“最懒的老手工程师”一样写代码，核心是一套决策梯子，支持十几个 Agent 工具，包括 Codex。本项目尊重它，没有抄它的措辞、结构和梯子。

不同点有三个：第一，本项目只做 Codex，用的是 Codex 自己的 `config.toml` 键、`AGENTS.md` 加载规则和原生钩子；第二，本项目不只给规则，还给能真正量 diff、拦提交、做快照的脚本；第三，本项目中文优先，为中国开发者写。

> English summary: Ponytail is a respected, popular Agent Skill with a similar spirit. This project differs: Codex-only (native config, AGENTS.md and hooks), enforcement scripts instead of rules alone, and Chinese-first.

## 常见问题

**装完 Codex 还是老样子，怎么办？**
先问 Codex一句：“你读到了哪些指令文件？”如果它没读到 `AGENTS.md`，检查两点：文件是不是在项目根目录、是不是超过了 32 KiB 上限。也可以直接看 `~/.codex/config.toml` 里 `model_verbosity` 是不是 `low`。

**提交被 pre-commit 拦住了怎么办？**
先看它报的是行数超了还是注释超了。行数超了就把改动拆小；注释超了就删掉解释“做了什么”的注释。确实有理由超标（比如一次性的大迁移），用 `git commit --no-verify` 跳过这一次。

**我已经有自己的 AGENTS.md，安装会覆盖吗？**
不会。默认是追加：原内容保留，老手规则加在末尾、带标记，重复安装也不会追加两遍。加 `--force` 才会整体替换。

**能用在 Cursor、Claude Code 上吗？**
`AGENTS.md` 模板本身是通用的，Cursor、Claude Code 也读这个文件；但 `config.toml` 片段和 `hooks.json` 是 Codex 专用的，别的工具用不上。

**改坏了怎么恢复？**
安装前先跑 `python3 scripts/snapshot.py create` 存一份快照，改坏了用 `snapshot.py restore <编号> --yes` 回来。恢复前脚本会再自动存一份当前状态。

> English summary: If Codex still acts the same, ask it which instruction files it loaded. If pre-commit blocks you, split the change or trim comments, or use `--no-verify` for a justified exception. Existing `AGENTS.md` files are appended to, never silently overwritten.

## 开发与测试

```bash
# 跑全部测试（只用标准库 unittest）
python3 -m unittest discover -s tests -v

# 手动试检查脚本
python3 scripts/check_diff.py --files examples/student_style.py  # 应该不通过
python3 scripts/check_diff.py --files examples/senior_style.py   # 应该通过
```

> English summary: Run tests with `python3 -m unittest discover -s tests -v`. Try the checker on the two example files to see it fail on the student style and pass on the senior style.

## License

MIT License，Copyright 2026 conveybarn-dot。详见 `LICENSE`。

# M6 找回会话（recall）+ 键位全可配 + 中英文（设计，2026-10-28 用户点头 MVP）

设计稿（有界面示意图）：https://claude.ai/artifact/4gZTbgirVFDqivKBkNXUos 第 2 版。本文是给 dev / tester 的定稿，与设计稿冲突以本文为准。

## 1. 要解决的事
用户经常关掉会话，过段时间想找回，只记得聊过什么，不记得哪个 worktree / 哪个 session。现有 tv `ccs` channel（~/.config/television/cable/ccs.toml + ~/.config/bin/cc-tv）一行一句、只搜用户消息、不知活没活着、和看板割裂。

## 2. 体验（已定）
- 一行 = 一个会话；片段 = 最匹配的那句 + 命中数；预览展开全部命中。
- 你说的和 agent 说的都搜（agent 只取每段回复首 200 字）；你说的同分优先。
- 两个入口一套界面：`agmux -r [关键词]`（= `agmux recall`，任何终端，不要 tmux）；看板里动作 `recall`（默认 `?`）。
- resume 原地起：`agmux -r` 里 enter → agmux 退出，同一终端 `cd <cwd> && exec claude --resume <id>` / `pi --session <文件>`。在跑的会话 enter 不动，底栏说它在跑（看板里 enter 跳 pane）。目录没了 enter 不动，底栏说原因。
- 看板里 enter 关了的会话：看板跑在普通 pane → 同上原地 exec（看板退出）；popup / --stay → 在会话 cwd 开 tmux 新窗口跑 resume 命令（T60 的 new-window 代码）再跳过去。
- 空查询 = 最近的会话（按 transcript mtime），片段是你最后说的一句（没有才用 agent 的最后一句）。
- 筛选面板（`recall_filter`，默认 ctrl+f）：来源多选（只列本机有会话的来源，默认全选）+ 范围单选（当前项目 / 全部历史，默认全部）。面板键：上下 = `[keys] down/up`，勾选 `recall_toggle`（space），全选 `recall_all`（a），清空 `recall_none`（A），esc 收起。`recall_scope`（ctrl+t）不开面板直接切范围。勾选不记住（每次打开全选 + 全部）。
- `recall_copy`（ctrl+y）复制 `cd '<cwd>' && claude --resume <id>` 整条；`recall_open`（ctrl+o）`$EDITOR` 开 transcript。
- 窄于 100 列不画预览。fork（alt+enter）v1 不做。
- **两段式（用户 2026-10-28 验收后定，和看板 `/` 一致）**：打字态里边打边筛，第一行预选（像 nvim incsearch），上下键挪选中；enter = 保留查询进**选择态**，不 resume。选择态：`down` / `up`（j / k、方向键，不回绕）挪选中，enter = resume；**不用 n / N**（用户 2026-10-28 改：列表已经是筛过的，和 nvim 的 search 不同，n / N 没意义），`search`（/）回输入框改查询（查询保留），esc 清空查询回打字态；打字态里查询为空再 esc 才退出屏幕（面板开着先收面板）。`agmux -r <关键词>` 带参数启动直接进选择态。ctrl+y / ctrl+o / ctrl+f / ctrl+t 两态都能用。
- **输入框（看板 `/` 和找回共用一个）**：真光标；left / right 挪光标，home / ctrl+a、end / ctrl+e 到头尾，alt+backspace / ctrl+w 删前一个词，字符插在光标处；光标位置按显示宽度算（中文 2 格）。这些编辑键固定不进 `[keys]`（同 backspace / ctrl+h / ctrl+c），模板头注里列出；打字态下 `[keys] left/right` 不起作用。
- **预览滚动**：`preview_down` / `preview_up` 默认加 ctrl+n / ctrl+p（`["pgdown","ctrl+n"]` / `["pgup","ctrl+p"]`），打字态和选择态都能滚；看板里同样生效（这两个键看板没占）。
- **鼠标（用户 2026-10-28）**：`agmux -r` 和看板 `?` 里都开鼠标（看板已开，嵌入时不再吞掉）。列表行单击 = 选中（不改打字 / 选择态）；同一行 400 ms 内再点一次 = 确认，打字态和选择态都算（动作等于选择态 enter：关了的 resume、在跑的看板里跳 pane、目录没了不动、窗口在建时忽略）；滚轮在列表区 = 选中行上下挪一行（不回绕）；滚轮在预览区 = 预览滚 3 行（同 ctrl+n/p）；滚轮落在框的边框上也算在框内；输入框、底栏上的点击和滚轮、边框上的点击不做事；筛选面板开着时鼠标一律忽略。
- **边框（像 television；用户 2026-10-29 改）**：输入框、列表、预览各一个边框，样式 `[layout] recall_border = "thick"`（`thick` ┏━┓ | `rounded` ╭─╮，默认 thick）。颜色：没焦点的框灰（`[colors] recall_border`，默认 `#6272a4`）；输入态输入框、选择态列表框用 `recall_focus`（默认 `#ff8ebe`），一眼看出焦点在哪；预览框始终 `recall_preview`（默认 `#bd93f9`）。标题嵌在上边框里：列表 `命中数/总数`，预览是会话名；输入框没有标题。
- **tab 切焦点（用户 2026-10-29）**：`focus_preview`（tab）在 输入框 → 列表 → 预览 → 输入框 之间轮转（输入框 = 打字态，列表 = 选择态，预览 = 预览态）。预览态：`down` / `up`（j / k、方向键）滚预览 1 行，`preview_down` / `preview_up` 3 行，enter = resume，esc 回列表，`search`（/）回输入框；有焦点的框用 `recall_focus`（预览有焦点时也是），其余照上一条。窄屏没有预览时 tab 只在输入框和列表之间轮转；预览态下窗口缩到没预览，回选择态；筛选面板开着时 tab 不做事。
- **resume 结束后 shell 留在会话目录（用户 2026-10-29）**：子进程改不了父 shell 的目录，所以走 shell 函数：`eval "$(agmux shell zsh)"` 定义一个 `agmux` 函数，每次调用设 `$AGMUX_CWD_FILE`，agmux 原地 exec 前把会话目录写进去，退出后函数 `cd` 过去。只有原地 exec 的两条路径写（`agmux -r`、看板普通 pane）；new-window 路径本来就在会话目录。`agmux setup` 的输出提示加这一句，不改 rc 文件。bash 同一段，fish 不做。

## 3. 来源接口
`internal/recall`：
```go
type Source interface {
    Name() string                      // "claude" | "pi" | "codex" | "agy"
    Files() ([]string, error)          // 本机全部 transcript 路径
    Read(path string, from int64) (Head, []Line, int64, error) // 从偏移读到末尾：会话头（可能部分更新）、新句子、新偏移
    Resume(h Head) []string            // argv：claude --resume <id> / pi --session <file>
}
type Head struct{ ID, CWD, Name, Branch, Agent string; Live bool }
type Line struct{ Role byte /* '>' 用户 '<' agent */; At time.Time; Text string }
```
- Claude：`~/.claude/projects/*/*.jsonl`（`$CLAUDE_CONFIG_DIR` 优先）；头：cwd、customTitle / aiTitle 最后一次、agent-name、gitBranch（store 现成读法）；句：type=user 非 isMeta 的文本块、type=assistant 的 text 块首 200 字。
- pi：`~/.pi/agent/sessions/*/*.jsonl`（`$PI_CODING_AGENT_DIR`）；头：首行 type=session 的 cwd / id，名字 = 最后一条 session_info.name，没有用第一句；句：type=message 的 role user / assistant 的 text 块。
- **codex（用户 2026-12-02 加）**：`$CODEX_HOME/sessions/**/rollout-*.jsonl`（默认 `~/.codex`）。头：`session_meta` 的 session id、cwd（没有就取第一条 `turn_context` 的 cwd）、git 分支（session_meta 里有就取）；名字 = 第一句用户的话（codex 没有会话名）。句：`response_item` 里 `type=message` 的 role `user`（input_text）和 `assistant`（output_text）；role `developer` / `system`、`reasoning`、工具调用和输出、`event_msg`、`token_*` 都不是句子；用户消息里 codex 自己注入的块（`<environment_context>`、`<user_instructions>`、`# AGENTS.md instructions` 开头的）不是句子。`codex exec` 起的非交互会话也收（编排者派给 codex 的活，用户也会想找回）。Resume：在会话目录 `codex resume <id>`。
- **agy（Antigravity CLI，用户 2026-12-02 加）**：会话正文在 `~/.gemini/antigravity-cli/conversations/<id>.db`，是 SQLite 里的 protobuf，没有公开格式，**不读**。只读 `~/.gemini/antigravity-cli/history.jsonl`：每行一次用户输入（`display` 文本、`timestamp` 毫秒、`workspace` = cwd、`conversationId`）；`type=slash_command` 和没有 conversationId 的行不收。所以 agy 会话**只能按你说过的话找，agent 的回答搜不到、预览里也没有**。名字 = 第一句。Resume：在 workspace 目录 `agy --conversation <id>`。一个 history 文件装着所有会话，所以接口拆成两种（T102 定稿）：Source 只剩 Name / Files / Resume；transcriptSource 加按偏移的 Read（claude、pi、codex，一个文件一个会话）；historySource 加 Read(path) 一次返回多个会话（agy，按 conversationId 分组，文件 size / mtime 变了整读重建，会话按最后一次输入排序）。
- opencode：不实现。
- 在跑的：和看板同一份 store 会话表按 id 合并（Live、pane、状态）。

## 4. 索引
- `$XDG_CACHE_HOME/agmux/recall/<来源>-<id>.json`：来源、id、path、cwd、名字、分支、mtime、size、offset、lines[]（≤300 句你的 + ≤300 句 agent 的，每句 ≤200 字，去重），`v` 版本号（格式变了整体重建）。原子写。
- 打开：stat 全部文件；mtime / size 变了从 offset 续读；size < offset 整读；文件没了删索引。
- 首次：后台协程按 mtime 新→旧建，边建边出，顶栏 `索引中 n / N`；`agmux -r --reindex` 清缓存重建。
- **脱敏（2026-12-03 Codex 审查发现）**：所有来源的句子进缓存前，把密钥形状的串（Google API key、GitHub / npm token、sk- 开头的 key、AWS access key id、Bearer 长串）换成 `[redacted]`；规则改了就升缓存版本整体重建，旧缓存里的明文一起被覆盖。
- 噪音：`This session is being continued`、`<local-command`、`<command-name`、`<task-notification`、`<system-reminder`、`[Request interrupted`、工具结果、<4 字。`[Image #n]` 留。
- 匹配：全内存，`internal/fuzzy`；每句匹配串 = `来源 项目 分支 会话名 句子`；会话分 = 最高句分，用户句优先，再 mtime。筛选先过滤再匹配。实测每次按键 > 50 ms 才加防抖。

## 5. 键位全可配（用户 2026-10-28）
看板和找回里每个按键都在 `[keys]` 下，`agmux config` 模板列全。找回新增动作：`recall`（?）、`recall_filter`（ctrl+f）、`recall_scope`（ctrl+t）、`recall_copy`（ctrl+y）、`recall_open`（ctrl+o）、`recall_toggle`（space）、`recall_all`（a）、`recall_none`（A）；上下 / 翻预览 / esc / 改查询复用现有 `down` `up` `preview_down` `preview_up` `quit` `search`；`next_match` / `prev_match` 在找回里不用。输入框打字状态下只有 ctrl / alt 组合和方向键算动作，字母是字符（同 `/`）。核：看板现有键是否有硬编码没走 `[keys]` 的（如选择框里的 a、预览滚轮、ctrl+d/u、n/N、g 循环），一并收进 `[keys]`。

## 6. 中英文（用户 2026-10-28）
`[ui] language = "en"`（`en` | `zh`，默认 en；`$AGMUX_LANG` 可覆盖，便于测试）。`internal/i18n`：`T(key string, args ...any) string`，两张表（en / zh）同一组 key，缺 zh 回落 en，缺 key 返回 key 本身并在测试里断言两表 key 集合相等。范围：看板和找回里用户看到的全部文案（底栏、消息行、预览标题、选择框、提示、找回的列头 / 顶栏 / 面板 / 底栏），`agmux setup` 的输出。不翻：`agmux config` 模板注释、`agmux show` 列、日志 / stderr 错误、README。宽度：zh 文案按显示宽度算（现有 ansi.StringWidth），底栏截断逻辑不变。

## 7. 不做
会话链合并、assistant 全文 / thinking / 工具输出、删会话 / 改名 / 时间范围、窄屏全屏预览、opencode、agy 的 agent 回答（protobuf）、fork、记住筛选。tv channel 先留。

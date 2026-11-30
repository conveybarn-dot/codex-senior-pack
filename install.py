#!/usr/bin/env python3
"""Codex 老手包 · 一键安装脚本（只用 Python 标准库）。

它会做四件事：
  1. 把老手版 AGENTS.md 装进目标项目；
  2. 把配置片段合并进 ~/.codex/config.toml（先备份原文件）；
  3. 把检查脚本装进目标项目的 .codex-senior/ 目录；
  4. 装 Codex 钩子（.codex/hooks.json）和 git pre-commit 钩子。

用法：
    python3 install.py                          # 装到当前目录
    python3 install.py --target ~/my-project    # 装到指定项目
    python3 install.py --dry-run                # 只看会做什么，什么都不改
    python3 install.py --force                  # 已有文件也直接覆盖
    python3 install.py --no-config              # 不碰 ~/.codex/config.toml
    python3 install.py --no-hooks               # 不装钩子

安全规则：
- 已有的 AGENTS.md 不会直接覆盖：默认把老手规则作为一段追加进去
  （带标记，重复安装不会追加两遍）；加 --force 才会整体替换。
- 改 ~/.codex/config.toml 之前一定先备份；已有的配置项不会被悄悄改掉，
  只补没有的项；有冲突的值会先告诉你，除非加 --force。
- --dry-run 下什么文件都不写，只打印计划。
"""

import argparse
import datetime
import json
import os
import re
import shutil
import sys

PACK_DIR = os.path.dirname(os.path.abspath(__file__))
AGENTS_MARKER_BEGIN = "<!-- codex-senior-pack:begin -->"
AGENTS_MARKER_END = "<!-- codex-senior-pack:end -->"

# 从配置片段里取出来的键（安装时只补这些键，别的键不动）
SNIPPET_KEYS = ["model_verbosity", "model_reasoning_summary"]


def log(msg):
    print(msg)


def _stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _write(path, text):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _toml_keys(text):
    """粗略找出 TOML 文本里出现过的顶层键名（忽略注释行）。

    只用来判断“这个键是不是已经有了”，不做完整解析，
    这样 Python 3.10 没有 tomllib 也能工作。
    """
    keys = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*=", stripped)
        if match:
            keys[match.group(1)] = stripped
    return keys


def _snippet_active_lines():
    """读配置片段，返回生效的（未注释的）键值行。"""
    path = os.path.join(PACK_DIR, "templates", "config-snippet.toml")
    lines = []
    for line in _read(path).splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)", stripped)
        if match and match.group(1) in SNIPPET_KEYS:
            lines.append((match.group(1), stripped))
    return lines


def install_agents(target, dry_run, force):
    """装 AGENTS.md。"""
    template = _read(os.path.join(PACK_DIR, "templates", "AGENTS-senior.md"))
    dest = os.path.join(target, "AGENTS.md")
    if not os.path.exists(dest):
        if dry_run:
            log(f"[预览] 新建 {dest}（老手版 AGENTS.md，全文）")
        else:
            _write(dest, template)
            log(f"已新建 {dest}")
        return True
    existing = _read(dest)
    if AGENTS_MARKER_BEGIN in existing:
        log(f"已安装过：{dest} 里已经有老手包的规则，跳过。")
        return False
    if force:
        if dry_run:
            log(f"[预览] 覆盖 {dest}（--force，全文替换为老手版）")
        else:
            _write(dest, template)
            log(f"已覆盖 {dest}（--force）")
        return True
    section = (
        f"\n\n{AGENTS_MARKER_BEGIN}\n"
        f"<!-- 以下规则由 Codex 老手包追加；删掉这两行标记之间的内容即可卸载 -->\n"
        f"{template}\n{AGENTS_MARKER_END}\n"
    )
    if dry_run:
        log(f"[预览] {dest} 已存在，把老手规则追加到文件末尾（带标记，不覆盖原内容）")
    else:
        _write(dest, existing.rstrip("\n") + "\n" + section)
        log(f"已追加：{dest}（原内容保留，老手规则加在末尾）")
    return True


def install_config(codex_home, dry_run, force):
    """把配置片段合并进 ~/.codex/config.toml，先备份。"""
    config_path = os.path.join(codex_home, "config.toml")
    snippet_lines = _snippet_active_lines()
    if not os.path.exists(config_path):
        if dry_run:
            log(f"[预览] 新建 {config_path}，写入：")
            for _, line in snippet_lines:
                log(f"         {line}")
        else:
            os.makedirs(codex_home, exist_ok=True)
            header = (
                "# Codex 老手包合并的配置（install.py 生成）\n"
                "# 模型名字换得很快，这里不写死默认模型。\n\n"
            )
            _write(config_path, header + "\n".join(l for _, l in snippet_lines) + "\n")
            log(f"已新建 {config_path}")
        return True

    existing = _read(config_path)
    present = _toml_keys(existing)
    to_add = []
    conflicts = []
    for key, line in snippet_lines:
        if key not in present:
            to_add.append(line)
        elif present[key] != line:
            conflicts.append((key, present[key], line))
    if not to_add and not conflicts:
        log(f"已是最新：{config_path} 里老手包的配置都已存在。")
        return False

    backup = config_path + ".bak." + _stamp()
    if dry_run:
        log(f"[预览] 备份 {config_path} 到 {backup}")
        for line in to_add:
            log(f"[预览] 追加配置：{line}")
        for key, old, new in conflicts:
            if force:
                log(f"[预览] 覆盖配置：{key}：{old} → {new}（--force）")
            else:
                log(f"[注意] 冲突跳过：{key} 你已经设为 {old}，老手包建议 {new}（加 --force 才覆盖）")
        return True

    shutil.copy2(config_path, backup)
    log(f"已备份原配置到 {backup}")
    new_text = existing.rstrip("\n") + "\n"
    if to_add:
        new_text += "\n# Codex 老手包追加的配置\n" + "\n".join(to_add) + "\n"
        for line in to_add:
            log(f"已追加配置：{line}")
    if conflicts:
        for key, old, new in conflicts:
            if force:
                new_text = re.sub(
                    r"(?m)^(\s*" + re.escape(key) + r"\s*=).*$", new, new_text, count=1
                )
                log(f"已覆盖配置：{key}：{old} → {new}（--force）")
            else:
                log(f"冲突跳过：{key} 你已经设为 {old}，老手包建议 {new}（加 --force 才覆盖）")
    _write(config_path, new_text)
    return True


def install_scripts(target, dry_run):
    """把检查脚本复制到目标项目的 .codex-senior/scripts/。"""
    dest_dir = os.path.join(target, ".codex-senior", "scripts")
    for name in ("check_diff.py", "snapshot.py"):
        src = os.path.join(PACK_DIR, "scripts", name)
        dest = os.path.join(dest_dir, name)
        if dry_run:
            log(f"[预览] 复制 {src} → {dest}")
        else:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copy2(src, dest)
            log(f"已复制 {dest}")


def _merge_hooks(existing_hooks, pack_hooks):
    """把老手包的钩子合并进已有的 hooks.json（按事件 + 命令去重）。"""
    merged = dict(existing_hooks)
    merged.setdefault("hooks", {})
    added = 0
    for event, groups in pack_hooks.get("hooks", {}).items():
        merged["hooks"].setdefault(event, [])
        have_commands = {
            hook.get("command")
            for group in merged["hooks"][event]
            for hook in group.get("hooks", [])
        }
        for group in groups:
            new_hooks = [h for h in group.get("hooks", []) if h.get("command") not in have_commands]
            if new_hooks:
                merged["hooks"][event].append(
                    {"matcher": group.get("matcher"), "hooks": new_hooks}
                )
                added += len(new_hooks)
    return merged, added


def install_codex_hooks(target, dry_run, force):
    """装 .codex/hooks.json（Codex 原生钩子，需要在 Codex 里用 /hooks 信任后才生效）。"""
    src = os.path.join(PACK_DIR, "hooks", "hooks.json")
    pack_hooks = json.loads(_read(src))
    dest = os.path.join(target, ".codex", "hooks.json")
    if not os.path.exists(dest):
        if dry_run:
            log(f"[预览] 新建 {dest}（Codex 原生钩子：改前快照 + 回合结束检查）")
        else:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(src, dest)
            log(f"已新建 {dest}")
            log("提醒：新钩子要在 Codex 里用 /hooks 检查并信任后才会运行。")
        return True
    existing = json.loads(_read(dest))
    merged, added = _merge_hooks(existing, pack_hooks)
    if added == 0:
        log(f"已安装过：{dest} 里已有老手包的钩子，跳过。")
        return False
    backup = dest + ".bak." + _stamp()
    if dry_run:
        log(f"[预览] 备份 {dest} 到 {backup}，再合并进 {added} 个钩子")
    else:
        shutil.copy2(dest, backup)
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
        log(f"已备份原钩子到 {backup}，并合并进 {added} 个钩子")
        log("提醒：改动后的钩子要在 Codex 里用 /hooks 重新信任才会运行。")
    return True


def install_git_hook(target, dry_run, force):
    """装 git pre-commit 钩子（唯一真正拦得住提交的检查）。"""
    git_dir = os.path.join(target, ".git")
    if not os.path.isdir(git_dir):
        log("目标目录不是 git 仓库，跳过 pre-commit 钩子（可以以后在仓库里再跑一次安装）。")
        return False
    src = os.path.join(PACK_DIR, "hooks", "pre-commit")
    dest = os.path.join(git_dir, "hooks", "pre-commit")
    if os.path.exists(dest):
        existing = _read(dest)
        if "codex-senior" in existing.lower() or "codex 老手包" in existing:
            log(f"已安装过：{dest} 里已有老手包的 pre-commit 钩子，跳过。")
            return False
        if not force:
            log(f"跳过：{dest} 已存在且不是老手包的钩子，不覆盖（加 --force 才覆盖）。")
            return False
    if dry_run:
        log(f"[预览] 安装 git pre-commit 钩子到 {dest}")
    else:
        shutil.copy2(src, dest)
        os.chmod(dest, 0o755)
        log(f"已安装 git pre-commit 钩子：{dest}")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description="Codex 老手包 · 一键安装")
    parser.add_argument("--target", default=".", help="要安装到的项目目录（默认当前目录）")
    parser.add_argument("--dry-run", action="store_true", help="只看会做什么，什么都不改")
    parser.add_argument("--force", action="store_true", help="已有文件也直接覆盖")
    parser.add_argument("--no-config", action="store_true", help="不碰 ~/.codex/config.toml")
    parser.add_argument("--no-hooks", action="store_true", help="不装 Codex 钩子和 git 钩子")
    parser.add_argument("--codex-home", default=None, help="Codex home 目录（默认 $CODEX_HOME 或 ~/.codex）")
    args = parser.parse_args(argv)

    target = os.path.abspath(args.target)
    if not os.path.isdir(target):
        print(f"目标目录不存在：{target}", file=sys.stderr)
        return 1
    codex_home = args.codex_home or os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")

    if args.dry_run:
        log("【试运行模式】下面只列出要做的事，不会改任何文件：")
    log(f"目标项目：{target}")
    log(f"Codex home：{codex_home}")
    log("")

    log("1）安装 AGENTS.md ……")
    install_agents(target, args.dry_run, args.force)
    log("")
    if not args.no_config:
        log("2）合并 ~/.codex/config.toml ……")
        install_config(codex_home, args.dry_run, args.force)
        log("")
    log("3）安装检查脚本到 .codex-senior/scripts/ ……")
    install_scripts(target, args.dry_run)
    log("")
    if not args.no_hooks:
        log("4）安装 Codex 钩子（.codex/hooks.json）……")
        install_codex_hooks(target, args.dry_run, args.force)
        log("")
        log("5）安装 git pre-commit 钩子 ……")
        install_git_hook(target, args.dry_run, args.force)
        log("")

    log("完成。")
    if args.dry_run:
        log("上面是试运行，没有改任何文件。去掉 --dry-run 再跑一次就是正式安装。")
    else:
        log("接下来：在 Codex 里跑 /hooks 检查并信任新钩子，然后正常用 Codex 干活就行。")
        log("如果它还是写得像个新手，先看一眼 AGENTS.md 有没有被读到（问 Codex：你读到了哪些指令文件？）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

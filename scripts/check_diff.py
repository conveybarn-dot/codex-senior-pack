#!/usr/bin/env python3
"""检查 git diff：新增行数、注释占比、TODO 与调试残留。

用法：
    python3 check_diff.py --git [--staged] [--base HEAD]
    python3 check_diff.py --file patch.diff
    python3 check_diff.py --files a.py b.js
    cat patch.diff | python3 check_diff.py

只用标准库。判断依据是简单的文本启发规则，不是语义理解：
它能发现“注释太多、改动太大、TODO 没清”，但判断不了“这段注释有没有必要”。
所以它适合当门禁和提醒，不适合当唯一的代码评审。

超预算时退出码为 1；只超警告项时退出码为 0。
"""

import argparse
import re
import subprocess
import sys
from collections import defaultdict

# 按文件后缀分的行注释标记
LINE_COMMENT = {
    ".py": ["#"],
    ".rb": ["#"],
    ".sh": ["#"],
    ".bash": ["#"],
    ".yaml": ["#"],
    ".yml": ["#"],
    ".toml": ["#"],
    ".js": ["//"],
    ".ts": ["//"],
    ".tsx": ["//"],
    ".jsx": ["//"],
    ".java": ["//"],
    ".c": ["//"],
    ".h": ["//"],
    ".cpp": ["//"],
    ".cc": ["//"],
    ".go": ["//"],
    ".rs": ["//"],
    ".php": ["//"],
    ".swift": ["//"],
    ".kt": ["//"],
    ".scala": ["//"],
    ".sql": ["--"],
    ".lua": ["--"],
}

# 按文件后缀分的块注释起止标记
BLOCK_COMMENT = {
    ".js": ("/*", "*/"),
    ".ts": ("/*", "*/"),
    ".tsx": ("/*", "*/"),
    ".jsx": ("/*", "*/"),
    ".java": ("/*", "*/"),
    ".c": ("/*", "*/"),
    ".h": ("/*", "*/"),
    ".cpp": ("/*", "*/"),
    ".cc": ("/*", "*/"),
    ".go": ("/*", "*/"),
    ".rs": ("/*", "*/"),
    ".php": ("/*", "*/"),
    ".swift": ("/*", "*/"),
    ".kt": ("/*", "*/"),
    ".scala": ("/*", "*/"),
    ".css": ("/*", "*/"),
    ".html": ("<!--", "-->"),
    ".xml": ("<!--", "-->"),
}

TODO_RE = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b", re.IGNORECASE)
DEBUG_RE = re.compile(r"\b(console\.log|debugger|print\(|fmt\.Println|System\.out\.println)\b")
BARE_EXCEPT_RE = re.compile(r"^\s*except\s*:\s*(#.*)?$")


def _suffix(path):
    idx = path.rfind(".")
    return path[idx:].lower() if idx >= 0 else ""


def _is_comment_line(line, suffix, in_block):
    """判断一行（去掉首尾空白后）是不是纯注释行。返回 (是不是注释, 更新后的块注释状态)。"""
    stripped = line.strip()
    if not stripped:
        return False, in_block
    block = BLOCK_COMMENT.get(suffix)
    if in_block:
        if block and block[1] in stripped:
            return True, False
        return True, True
    if block and stripped.startswith(block[0]):
        if block[1] in stripped[len(block[0]):]:
            return True, False
        return True, True
    for marker in LINE_COMMENT.get(suffix, []):
        if stripped.startswith(marker):
            return True, False
    return False, False


def analyze_added_lines(added_by_file):
    """分析每个文件的新增行。返回总统计和分文件统计。"""
    per_file = {}
    total_added = 0
    total_comment = 0
    total_todo = 0
    total_debug = 0
    total_bare_except = 0
    for path, lines in added_by_file.items():
        suffix = _suffix(path)
        comment = 0
        todo = 0
        debug = 0
        bare_except = 0
        in_block = False
        for line in lines:
            is_comment, in_block = _is_comment_line(line, suffix, in_block)
            if is_comment:
                comment += 1
            if TODO_RE.search(line):
                todo += 1
            if DEBUG_RE.search(line):
                debug += 1
            if suffix == ".py" and BARE_EXCEPT_RE.match(line):
                bare_except += 1
        per_file[path] = {
            "added": len(lines),
            "comment": comment,
            "todo": todo,
            "debug": debug,
            "bare_except": bare_except,
        }
        total_added += len(lines)
        total_comment += comment
        total_todo += todo
        total_debug += debug
        total_bare_except += bare_except
    summary = {
        "added": total_added,
        "comment": total_comment,
        "ratio": (total_comment / total_added) if total_added else 0.0,
        "todo": total_todo,
        "debug": total_debug,
        "bare_except": total_bare_except,
        "files": len(added_by_file),
    }
    return summary, per_file


def parse_unified_diff(text):
    """解析 unified diff，返回 {文件路径: [新增行, ...]}。"""
    added_by_file = defaultdict(list)
    current = None
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            current = None
            continue
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            if path.startswith("b/"):
                path = path[2:]
            current = path
            added_by_file.setdefault(current, [])
            continue
        if raw.startswith("--- "):
            continue
        if raw.startswith("Binary files "):
            current = None
            continue
        if current is None:
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            added_by_file[current].append(raw[1:])
    return {k: v for k, v in added_by_file.items() if v}


def analyze_files(paths):
    """直接分析文件全文（用于 --files 模式）。"""
    added_by_file = {}
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                added_by_file[path] = f.read().splitlines()
        except OSError as exc:
            print(f"警告：读不到 {path}：{exc}", file=sys.stderr)
    return added_by_file


def git_diff(staged=False, base="HEAD"):
    cmd = ["git", "diff"]
    if staged:
        cmd.append("--cached")
    elif base:
        cmd.append(base)
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"git diff 失败：{result.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return result.stdout


def report(summary, per_file, max_added, max_ratio, quiet=False):
    lines = []
    lines.append("—— diff 检查结果 ——")
    lines.append(f"文件数：{summary['files']} 个")
    lines.append(f"新增行：{summary['added']} 行（上限 {max_added} 行）")
    lines.append(
        f"注释行：{summary['comment']} 行，占比 {summary['ratio']:.1%}（上限 {max_ratio:.0%}）"
    )
    if summary["todo"]:
        lines.append(f"提醒：新增行里有 {summary['todo']} 处 TODO / FIXME / XXX")
    if summary["debug"]:
        lines.append(f"提醒：新增行里有 {summary['debug']} 处疑似调试输出（print / console.log 等）")
    if summary["bare_except"]:
        lines.append(f"提醒：新增行里有 {summary['bare_except']} 处空 except（会吞掉所有异常）")

    failed = []
    if summary["added"] > max_added:
        failed.append(f"新增行 {summary['added']} 行，超过上限 {max_added} 行：一次改动太大了，拆小一点再提交")
    if summary["ratio"] > max_ratio:
        failed.append(
            f"注释占比 {summary['ratio']:.1%}，超过上限 {max_ratio:.0%}："
            "注释只写“为什么”，删掉解释“做了什么”的注释"
        )
    if not quiet:
        for path in sorted(per_file):
            stat = per_file[path]
            ratio = (stat["comment"] / stat["added"]) if stat["added"] else 0.0
            lines.append(
                f"  {path}：+{stat['added']} 行，注释 {stat['comment']} 行（{ratio:.0%}）"
            )
    if failed:
        lines.append("❌ 不通过：")
        for item in failed:
            lines.append(f"  - {item}")
    else:
        lines.append("✅ 通过")
    print("\n".join(lines))
    return 1 if failed else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="检查 diff 的新增行数与注释占比（Codex 老手包）")
    parser.add_argument("--file", help="读取指定的 diff 文件")
    parser.add_argument("--git", action="store_true", help="用 git diff HEAD 分析当前改动")
    parser.add_argument("--staged", action="store_true", help="配合 --git，只分析已暂存的改动")
    parser.add_argument("--base", default="HEAD", help="配合 --git，diff 的基准（默认 HEAD）")
    parser.add_argument("--files", nargs="+", help="直接分析指定文件的全文")
    parser.add_argument("--max-added-lines", type=int, default=300, help="新增行数上限（默认 300）")
    parser.add_argument("--max-comment-ratio", type=float, default=0.25, help="注释占比上限（默认 0.25）")
    parser.add_argument("--quiet", action="store_true", help="只输出汇总，不列每个文件")
    args = parser.parse_args(argv)

    if args.files:
        added_by_file = analyze_files(args.files)
    elif args.file:
        with open(args.file, "r", encoding="utf-8", errors="ignore") as f:
            added_by_file = parse_unified_diff(f.read())
    elif args.git:
        added_by_file = parse_unified_diff(git_diff(staged=args.staged, base=args.base))
    else:
        added_by_file = parse_unified_diff(sys.stdin.read())

    if not added_by_file:
        print("没有检测到新增行，通过。")
        return 0
    summary, per_file = analyze_added_lines(added_by_file)
    return report(summary, per_file, args.max_added_lines, args.max_comment_ratio, args.quiet)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""改代码前的快照助手（Codex 老手包）。

原理很简单：改之前先把当前状态存一份，改坏了能回来。

- 在 git 仓库里：用 `git stash create` 生成一个悬空提交对象，
  只记录状态，不动你的工作区、不动你的暂存区。
  快照记录（提交哈希 + 时间）存在 .codex-senior/snapshots/ 里。
- 不在 git 仓库里：把目标目录的文件复制一份到
  .codex-senior/snapshots/<时间戳>/ 里（跳过 .git、虚拟环境、依赖目录和大于 1MB 的文件）。

用法：
    python3 snapshot.py create [--target DIR] [--message MSG] [--quiet]
    python3 snapshot.py list [--target DIR]
    python3 snapshot.py restore <快照编号> [--target DIR] --yes

安全规则：
- create 永远不改你的文件，只读。
- restore 会覆盖工作区文件，必须加 --yes 才会执行，并且会先再存一份当前状态。
- 快照不会自动删除，只在你手动删 .codex-senior/snapshots/ 里的文件时才会消失。
"""

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys

SNAPSHOT_DIRNAME = ".codex-senior"
RECORDS_DIRNAME = "snapshots"

SKIP_DIRS = {
    ".git", ".svn", ".hg", "__pycache__", "node_modules", ".venv", "venv",
    ".codex-senior", ".idea", ".vscode", "dist", "build", ".next", ".cache",
}
MAX_FILE_BYTES = 1 * 1024 * 1024  # 单个文件超过 1MB 不备份


def _now_stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _records_dir(target):
    return os.path.join(target, SNAPSHOT_DIRNAME, RECORDS_DIRNAME)


def _run_git(target, *args):
    result = subprocess.run(
        ["git", "-C", target, *args], capture_output=True, text=True
    )
    return result


def _is_git_repo(target):
    return _run_git(target, "rev-parse", "--git-dir").returncode == 0


def _git_head(target):
    result = _run_git(target, "rev-parse", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else None


def _load_records(target):
    records = []
    folder = _records_dir(target)
    if not os.path.isdir(folder):
        return records
    for name in sorted(os.listdir(folder)):
        if name.endswith(".json"):
            try:
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    records.append(json.load(f))
            except (OSError, json.JSONDecodeError):
                continue
    # 按编号排（编号是时间戳，所以就是时间顺序）；不能直接按文件名排，
    # 因为 "…-2.json" 在字典序里会排到 "….json" 前面。
    records.sort(key=lambda r: r.get("id", ""))
    return records


def _save_record(target, record):
    folder = _records_dir(target)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, record["id"] + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return path


def cmd_create(target, message, quiet):
    stamp = _now_stamp()
    # 同一秒内连存两次快照时，编号加后缀，避免后一份覆盖前一份的记录。
    base = stamp
    n = 1
    while os.path.exists(os.path.join(_records_dir(target), stamp + ".json")):
        n += 1
        stamp = f"{base}-{n}"
    if _is_git_repo(target):
        result = _run_git(target, "stash", "create")
        stash_hash = result.stdout.strip()
        if not stash_hash:
            if not quiet:
                print("工作区干净，没有改动需要快照。")
            return 0
        records = _load_records(target)
        if records and records[-1].get("stash") == stash_hash:
            if not quiet:
                print(f"和上一个快照内容相同，跳过（快照 {records[-1]['id']}）。")
            return 0
        record = {
            "id": stamp,
            "kind": "git",
            "stash": stash_hash,
            "head": _git_head(target),
            "message": message or "",
            "created": stamp,
        }
        path = _save_record(target, record)
        if not quiet:
            print(f"快照已保存：{stamp}")
            print(f"  方式：git stash create（工作区未动）")
            print(f"  提交：{stash_hash}")
            print(f"  记录：{path}")
            print(f"  恢复：python3 snapshot.py restore {stamp} --yes")
        return 0

    # 非 git 目录：复制文件
    dest = os.path.join(_records_dir(target), stamp)
    copied = 0
    skipped = 0
    for root, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            src = os.path.join(root, name)
            try:
                if os.path.getsize(src) > MAX_FILE_BYTES:
                    skipped += 1
                    continue
                rel = os.path.relpath(src, target)
                out = os.path.join(dest, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                shutil.copy2(src, out)
                copied += 1
            except OSError:
                skipped += 1
    record = {
        "id": stamp,
        "kind": "copy",
        "path": dest,
        "files": copied,
        "message": message or "",
        "created": stamp,
    }
    path = _save_record(target, record)
    if not quiet:
        print(f"快照已保存：{stamp}")
        print(f"  方式：复制文件（非 git 目录）")
        print(f"  文件：{copied} 个，跳过 {skipped} 个（过大或读不到）")
        print(f"  位置：{dest}")
        print(f"  记录：{path}")
    return 0


def cmd_list(target):
    records = _load_records(target)
    if not records:
        print("还没有快照。")
        return 0
    print(f"共 {len(records)} 个快照：")
    for record in records:
        extra = record.get("stash", record.get("path", ""))
        msg = f"（{record['message']}）" if record.get("message") else ""
        print(f"  {record['id']}  [{record['kind']}] {extra} {msg}")
    return 0


def cmd_restore(target, snapshot_id, yes):
    records = {r["id"]: r for r in _load_records(target)}
    record = records.get(snapshot_id)
    if record is None:
        print(f"找不到快照：{snapshot_id}，先用 list 看看有哪些。", file=sys.stderr)
        return 1
    if not yes:
        print("恢复会覆盖工作区文件，请确认后加上 --yes 再执行。", file=sys.stderr)
        print(f"恢复前会先自动再存一份当前状态。", file=sys.stderr)
        return 1

    # 恢复前先保一份当前状态
    print("先给当前状态存一份快照……")
    cmd_create(target, message="恢复前的自动备份", quiet=True)

    if record["kind"] == "git":
        result = _run_git(target, "checkout", record["stash"], "--", ".")
        if result.returncode != 0:
            print(f"恢复失败：{result.stderr.strip()}", file=sys.stderr)
            return 1
        print(f"已恢复到快照 {snapshot_id}（git 提交 {record['stash']}）。")
        print("注意：这只恢复了被跟踪文件的内容，未跟踪的新文件不受影响。")
        return 0

    src_dir = record["path"]
    if not os.path.isdir(src_dir):
        print(f"快照文件不见了：{src_dir}", file=sys.stderr)
        return 1
    restored = 0
    for root, dirs, files in os.walk(src_dir):
        for name in files:
            src = os.path.join(root, name)
            rel = os.path.relpath(src, src_dir)
            out = os.path.join(target, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            shutil.copy2(src, out)
            restored += 1
    print(f"已恢复 {restored} 个文件到快照 {snapshot_id} 的状态。")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="改代码前的快照助手（Codex 老手包）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_create = sub.add_parser("create", help="存一份当前状态的快照")
    p_create.add_argument("--target", default=".", help="目标目录（默认当前目录）")
    p_create.add_argument("--message", default="", help="给快照写一句备注")
    p_create.add_argument("--quiet", action="store_true", help="安静模式")

    p_list = sub.add_parser("list", help="列出已有快照")
    p_list.add_argument("--target", default=".", help="目标目录（默认当前目录）")

    p_restore = sub.add_parser("restore", help="恢复到某个快照")
    p_restore.add_argument("snapshot_id", help="快照编号（list 里看到的那串时间）")
    p_restore.add_argument("--target", default=".", help="目标目录（默认当前目录）")
    p_restore.add_argument("--yes", action="store_true", help="确认覆盖工作区文件")

    args = parser.parse_args(argv)
    target = os.path.abspath(args.target)
    if not os.path.isdir(target):
        print(f"目标目录不存在：{target}", file=sys.stderr)
        return 1
    if args.command == "create":
        return cmd_create(target, args.message, args.quiet)
    if args.command == "list":
        return cmd_list(target)
    if args.command == "restore":
        return cmd_restore(target, args.snapshot_id, args.yes)
    return 0


if __name__ == "__main__":
    sys.exit(main())

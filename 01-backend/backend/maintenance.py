"""本机数据库维护。恢复始终写入新目录，不会切换正在使用的工作区。"""

import argparse
import sqlite3
import sys
from pathlib import Path

from app.backup import BackupError, backup, restore, verify
from app.config import Settings, data_directory


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    save = commands.add_parser("backup", help="备份当前工作区并校验")
    save.add_argument("--data-dir", type=Path, help="显式指定数据目录，忽略 .env")
    check = commands.add_parser("verify", help="检查数据库文件、外键和版本")
    check.add_argument("file", type=Path)
    load = commands.add_parser("restore", help="将备份恢复到新目录")
    load.add_argument("file", type=Path)
    load.add_argument("--to", required=True, type=Path, help="相对项目根目录或绝对路径")
    args = cli.parse_args(argv)
    try:
        if args.command == "backup":
            folder = data_directory(args.data_dir) if args.data_dir else Settings.load().data_dir
            print(f"备份已校验并保存到 {backup(folder)}")
        elif args.command == "verify":
            print(f"检查通过，数据库版本为 {verify(args.file)}")
        else:
            target = restore(args.file, args.to)
            print(f"已恢复到 {target}。原工作区保持不变。")
    except (BackupError, ValueError) as exc:
        print(f"操作失败。{exc}", file=sys.stderr)
        return 1
    except OSError, sqlite3.Error:
        print("操作失败。请检查文件完整性、数据库占用、目录权限和磁盘空间。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

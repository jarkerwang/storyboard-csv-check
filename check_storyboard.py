"""Check shot IDs, asset paths, and durations in a storyboard CSV."""

import argparse
import csv
import re
import sys
from decimal import Decimal
from pathlib import Path

REQUIRED_COLUMNS = ("镜号", "素材路径", "时长")
DEFAULT_MIN_SECONDS = Decimal("0.5")
DEFAULT_MAX_SECONDS = Decimal("30")
SECONDS_PATTERN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_seconds(value: str) -> Decimal | None:
    """Read seconds written as an integer or decimal with a period."""
    if SECONDS_PATTERN.fullmatch(value):
        return Decimal(value)
    return None


def positive_seconds(value: str) -> Decimal:
    seconds = read_seconds(value.strip())
    if seconds is None or seconds <= 0:
        raise argparse.ArgumentTypeError("请填写大于 0 的秒数，例如 2.5。")
    return seconds


def check_storyboard(
    csv_path: Path, min_seconds: Decimal, max_seconds: Decimal
) -> tuple[int, list[str]]:
    """Return the number of checked rows and their diagnostics."""
    issues: list[str] = []
    first_shot_lines: dict[str, int] = {}
    row_count = 0

    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        header = [cell.strip() for cell in next(reader, [])]
        missing_columns = [column for column in REQUIRED_COLUMNS if column not in header]
        if missing_columns:
            names = "、".join(missing_columns)
            raise ValueError(f"缺少必填表头 {names}。首行须为逗号分隔的表头。")
        if any(header.count(column) > 1 for column in REQUIRED_COLUMNS):
            raise ValueError("表头中的镜号、素材路径和时长各只能出现一次。")

        shot_column, asset_column, duration_column = (
            header.index(column) for column in REQUIRED_COLUMNS
        )
        previous_line = reader.line_num

        for row in reader:
            line = previous_line + 1
            previous_line = reader.line_num
            if not row or (len(row) == 1 and not row[0].strip()):
                continue

            row_count += 1
            location = f"第 {line} 行"
            if len(row) != len(header):
                issues.append(
                    f"{location} [列数不符] 应有 {len(header)} 列，实际有 {len(row)} 列。"
                )
                continue

            shot = row[shot_column].strip()
            asset = row[asset_column].strip()
            duration = row[duration_column].strip()

            if not shot:
                issues.append(f"{location} [镜号为空] 请填写镜号。")
            elif shot in first_shot_lines:
                first_line = first_shot_lines[shot]
                issues.append(f"{location} [重复镜号] {shot!r} 首次出现在第 {first_line} 行。")
            else:
                first_shot_lines[shot] = line

            if not asset:
                issues.append(f"{location} [缺失素材] 素材路径为空。")
            else:
                asset_path = csv_path.parent / asset
                try:
                    if not asset_path.is_file():
                        issues.append(f"{location} [缺失素材] 找不到文件 {asset!r}。")
                except OSError as error:
                    reason = error.strerror or str(error)
                    issues.append(f"{location} [素材无法检查] {asset!r}（{reason}）。")

            seconds = read_seconds(duration)
            if seconds is None:
                issues.append(
                    f"{location} [时长异常] {duration!r} 应为秒数，例如 2.5。"
                )
            elif not min_seconds <= seconds <= max_seconds:
                issues.append(
                    f"{location} [时长异常] {duration} 秒超出 {min_seconds}–{max_seconds} 秒范围。"
                )

    if row_count == 0:
        raise ValueError("CSV 没有分镜数据行。")
    return row_count, issues


def main() -> int:
    parser = argparse.ArgumentParser(description="检查 CSV 分镜表。")
    parser.add_argument("csv_file", type=Path, metavar="CSV", help="UTF-8 CSV 文件路径")
    parser.add_argument(
        "--min-seconds", type=positive_seconds, default=DEFAULT_MIN_SECONDS,
        help="允许的最短时长（秒，默认 %(default)s）",
    )
    parser.add_argument(
        "--max-seconds", type=positive_seconds, default=DEFAULT_MAX_SECONDS,
        help="允许的最长时长（秒，默认 %(default)s）",
    )
    parser.add_argument("--version", action="version", version="storyboard-csv-check 0.1.0")
    args = parser.parse_args()
    if args.min_seconds > args.max_seconds:
        parser.error("最短时长不能大于最长时长。")

    try:
        row_count, issues = check_storyboard(
            args.csv_file, args.min_seconds, args.max_seconds
        )
    except UnicodeDecodeError:
        print("无法检查。请将分镜表另存为 UTF-8 CSV 再试。", file=sys.stderr)
        return 2
    except (OSError, csv.Error, ValueError) as error:
        print(f"无法检查 {str(args.csv_file)!r}。{error}", file=sys.stderr)
        return 2

    for issue in issues:
        print(issue)
    print(f"检查了 {row_count} 条分镜，发现 {len(issues)} 项问题。")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""企微百问短视频：文案审核、素材分析、Remotion props、兜底渲染与质检。"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULTS_PATH = SKILL_DIR / "assets" / "defaults.json"
CONFIG_NAME = "project.json"
FIELD_MAP = {"标题": "title", "答案": "solution", "收益": "value", "模板": "template"}
PUNCTUATION = set("，。！？；：、）》】」』”’…,.!?;:")


def now_iso() -> str:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds")


def die(message: str) -> None:
    raise SystemExit(f"错误：{message}")


def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        die(f"找不到文件：{path}")
    except json.JSONDecodeError as exc:
        die(f"JSON 格式错误：{path}（{exc}）")


def save_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, text=True, capture_output=True)
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        die(f"命令执行失败：{' '.join(command[:3])}\n{detail[-2000:]}")
    return result


def require_tool(name: str) -> None:
    if shutil.which(name) is None:
        die(f"缺少依赖：{name}")


def normalize_text(value: str) -> str:
    lines = [line.strip() for line in value.replace("\r\n", "\n").split("\n")]
    return "\n".join(line for line in lines if line).strip()


def parse_copy_file(path: Path) -> dict[str, dict[str, str]]:
    """解析以 ## 条目 + 模板/标题/答案/收益 组成的 Markdown。"""
    text = path.read_text(encoding="utf-8")
    entries: dict[str, dict[str, str]] = {}
    current_id: str | None = None
    current_field: str | None = None
    buffers: dict[str, list[str]] = {}

    def flush_entry() -> None:
        nonlocal buffers
        if current_id is None:
            return
        parsed = {
            key: normalize_text("\n".join(lines)) for key, lines in buffers.items()
        }
        if any(parsed.get(key) for key in ("title", "solution", "value")):
            entries[current_id] = parsed
        buffers = {}

    for raw_line in text.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*$", raw_line)
        if heading:
            flush_entry()
            current_id = heading.group(1).strip()
            current_field = None
            continue
        if current_id is None:
            continue
        field = re.match(r"^(模板|标题|答案|收益)\s*[：:]\s*(.*)$", raw_line.strip())
        if field:
            current_field = FIELD_MAP[field.group(1)]
            buffers.setdefault(current_field, [])
            if field.group(2).strip():
                buffers[current_field].append(field.group(2).strip())
            continue
        if current_field is not None:
            buffers[current_field].append(raw_line)
    flush_entry()
    return entries


def compact_entry(entry: dict[str, str]) -> dict[str, str]:
    return {
        "template": entry.get("template", ""),
        "title": entry.get("title", ""),
        "solution": entry.get("solution", ""),
        "value": entry.get("value", ""),
    }


def entry_hash(entry: dict[str, str]) -> str:
    payload = json.dumps(
        compact_entry(entry), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def project_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    return path


def config_path(project: Path) -> Path:
    return project / CONFIG_NAME


def load_project(value: str) -> tuple[Path, dict[str, Any]]:
    project = project_path(value)
    return project, load_json(config_path(project))


def current_source_entry(config: dict[str, Any]) -> dict[str, str]:
    source_path = Path(config["source"]["path"])
    entries = parse_copy_file(source_path)
    item_id = config["entry_id"]
    if item_id not in entries:
        die(f"文案源文件中已找不到条目：{item_id}")
    return compact_entry(entries[item_id])


def freshness(config: dict[str, Any], *, require_approval: bool = False) -> tuple[bool, str]:
    current = current_source_entry(config)
    current_hash = entry_hash(current)
    prepared_hash = config["source"]["entry_hash"]
    if current_hash != prepared_hash:
        return False, "源文案条目在项目建立后已经变化，请重新 prepare 并复核"
    if require_approval:
        copy = config["copy"]
        if copy.get("status") != "approved" or not copy.get("approved"):
            return False, "文案尚未明确确认"
        approval_hash = copy.get("approval", {}).get("source_entry_hash")
        if approval_hash != current_hash:
            return False, "确认记录已过期，请重新确认文案"
    return True, "当前"


def text_char_count(copy: dict[str, str]) -> int:
    return sum(
        len(re.sub(r"\s+", "", copy.get(key, "")))
        for key in ("title", "solution", "value")
    )


def suggested_duration(copy: dict[str, str]) -> float:
    count = text_char_count(copy)
    if count <= 38:
        return 8.0
    if count <= 49:
        return 10.0
    return 12.0


def timing_for(duration: float) -> dict[str, float]:
    solution_at = 2.0
    value_at = min(5.2, round(duration - 3.2, 1))
    return {
        "duration": round(duration, 3),
        "title_at": 0.0,
        "solution_at": solution_at,
        "value_at": value_at,
        "full_card_hold": round(duration - value_at, 3),
    }


def diff_block(label: str, before: str, after: str) -> str:
    if before == after:
        return f"### {label}\n\n未调整：{before}\n"
    diff = "\n".join(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile="原文",
            tofile="建议稿",
            lineterm="",
        )
    )
    return f"### {label}\n\n```diff\n{diff}\n```\n"


def write_review(project: Path, config: dict[str, Any]) -> None:
    copy = config["copy"]
    original = copy["original"]
    proposed = copy["proposed"]
    changed = [key for key in ("title", "solution", "value") if original[key] != proposed[key]]
    field_names = {"title": "标题", "solution": "解决方案", "value": "业务价值"}
    status_names = {"pending": "待确认", "approved": "已确认"}
    fresh, fresh_message = freshness(config, require_approval=False)
    approval = copy.get("approval") or {}
    lines = [
        f"# {config['entry_id']} 文案发布审核",
        "",
        f"- 状态：{status_names.get(copy.get('status'), copy.get('status'))}",
        f"- 源条目：{'当前' if fresh else '已变化'}",
        f"- 原文字数：{text_char_count(original)}",
        f"- 建议稿字数：{text_char_count(proposed)}",
        f"- 建议时长：{suggested_duration(proposed):.0f} 秒",
        f"- 当前制作时长：{float(config['timing']['duration']):.0f} 秒",
        f"- 背景模板：{config.get('background_type', 'person')}",
        f"- 调整字段：{', '.join(field_names[key] for key in changed) if changed else '无，按原文确认'}",
        f"- 调整理由：{copy.get('proposal_reason') or '无'}",
    ]
    if not fresh:
        lines.append(f"- 阻断原因：{fresh_message}")
    if approval:
        lines.extend(
            [
                f"- 确认人：{approval.get('reviewer', '')}",
                f"- 确认时间：{approval.get('reviewed_at', '')}",
            ]
        )
    lines.extend(
        [
            "",
            diff_block("标题", original["title"], proposed["title"]),
            diff_block("解决方案", original["solution"], proposed["solution"]),
            diff_block("业务价值", original["value"], proposed["value"]),
        ]
    )
    (project / "copy-review.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def cmd_prepare(args: argparse.Namespace) -> None:
    source = Path(args.source).expanduser().resolve()
    video = Path(args.video).expanduser().resolve()
    music = Path(args.music).expanduser().resolve() if args.music else None
    project = project_path(args.project)
    if not source.is_file():
        die(f"文案源文件不存在：{source}")
    if not video.is_file():
        die(f"视频素材不存在：{video}")
    if music and not music.is_file():
        die(f"背景音乐不存在：{music}")
    if config_path(project).exists() and not args.force:
        die(f"{config_path(project)} 已存在；确认覆盖时使用 --force")
    entries = parse_copy_file(source)
    if args.id not in entries:
        sample = "、".join(list(entries)[:8])
        die(f"找不到条目 {args.id}。示例条目：{sample}")
    original = compact_entry(entries[args.id])
    if not all(original.get(key) for key in ("title", "solution", "value")):
        die(f"条目 {args.id} 缺少标题、答案或收益")
    defaults = load_json(DEFAULTS_PATH)
    profile = defaults.get("profiles", {}).get(args.background_type)
    if profile is None:
        die(f"找不到背景模板：{args.background_type}")
    style = {**defaults["style"], **profile.get("style", {})}
    edit = {**defaults["edit"], **profile.get("edit", {})}
    duration = suggested_duration(original)
    config: dict[str, Any] = {
        "schema_version": 1,
        "entry_id": args.id,
        "background_type": args.background_type,
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "source": {
            "path": str(source),
            "entry_hash": entry_hash(original),
            "snapshot_at": now_iso(),
        },
        "copy": {
            "original": original,
            "proposed": dict(original),
            "approved": None,
            "status": "pending",
            "proposal_reason": "",
            "approval": None,
        },
        "media": {
            "video": str(video),
            "music": str(music) if music else None,
        },
        "edit": edit,
        "style": style,
        "canvas": defaults["canvas"],
        "timing": timing_for(duration),
        "analysis": None,
        "output": None,
    }
    project.mkdir(parents=True, exist_ok=True)
    save_json(config_path(project), config)
    write_review(project, config)
    print(f"已建立：{config_path(project)}")
    print(f"文案审核：{project / 'copy-review.md'}")
    print("当前状态：待确认，尚不能渲染")


def cmd_propose(args: argparse.Namespace) -> None:
    project, config = load_project(args.project)
    fresh, reason = freshness(config)
    if not fresh:
        die(reason)
    proposed = dict(config["copy"]["proposed"])
    for arg_name, key in (
        ("title", "title"),
        ("solution", "solution"),
        ("value", "value"),
    ):
        value = getattr(args, arg_name)
        if value is not None:
            proposed[key] = normalize_text(value)
    if not all(proposed.get(key) for key in ("title", "solution", "value")):
        die("标题、解决方案和业务价值都不能为空")
    config["copy"].update(
        {
            "proposed": proposed,
            "approved": None,
            "status": "pending",
            "proposal_reason": args.reason or "",
            "approval": None,
        }
    )
    config["timing"] = timing_for(suggested_duration(proposed))
    config["analysis"] = None
    config["updated_at"] = now_iso()
    save_json(config_path(project), config)
    write_review(project, config)
    print(f"建议稿已保存：{project / 'copy-review.md'}")
    print("当前状态：待用户确认")


def cmd_review(args: argparse.Namespace) -> None:
    project, config = load_project(args.project)
    write_review(project, config)
    print((project / "copy-review.md").read_text(encoding="utf-8"))


def cmd_approve(args: argparse.Namespace) -> None:
    if not args.yes:
        die("这是发布闸门；用户明确确认后请添加 --yes")
    project, config = load_project(args.project)
    fresh, reason = freshness(config)
    if not fresh:
        die(reason)
    current_hash = entry_hash(current_source_entry(config))
    proposed = dict(config["copy"]["proposed"])
    config["copy"].update(
        {
            "approved": proposed,
            "status": "approved",
            "approval": {
                "reviewer": args.reviewer or "用户",
                "reviewed_at": now_iso(),
                "source_entry_hash": current_hash,
                "note": args.note or "",
            },
        }
    )
    config["timing"] = timing_for(suggested_duration(proposed))
    config["updated_at"] = now_iso()
    save_json(config_path(project), config)
    write_review(project, config)
    print(f"文案已确认：{project / 'copy-review.md'}")
    print("发布闸门已打开，可以分析素材和渲染")


def ffprobe(path: Path) -> dict[str, Any]:
    require_tool("ffprobe")
    result = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            (
                "format=duration:"
                "stream=index,codec_type,codec_name,width,height,r_frame_rate,"
                "pix_fmt,color_space,color_transfer,color_primaries:"
                "stream_tags=rotate:"
                "stream_side_data=side_data_type,rotation"
            ),
            "-of",
            "json",
            str(path),
        ]
    )
    return json.loads(result.stdout)


def video_metadata(path: Path) -> dict[str, Any]:
    data = ffprobe(path)
    streams = data.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    if not video:
        die(f"文件不包含视频流：{path}")
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    side_data = video.get("side_data_list") or []
    rotation = next(
        (
            float(item["rotation"])
            for item in side_data
            if item.get("side_data_type") == "Display Matrix"
            and item.get("rotation") is not None
        ),
        float((video.get("tags") or {}).get("rotate", 0) or 0),
    )
    quarter_turn = int(round(rotation / 90)) % 2 != 0
    width = int(video["width"])
    height = int(video["height"])
    color_transfer = video.get("color_transfer")
    color_primaries = video.get("color_primaries")
    dolby_vision = any(
        str(item.get("side_data_type", "")).startswith("DOVI")
        for item in side_data
    )
    hdr = (
        color_transfer in {"arib-std-b67", "smpte2084"}
        or color_primaries == "bt2020"
        or dolby_vision
    )
    return {
        "duration": float(data["format"]["duration"]),
        "width": width,
        "height": height,
        "display_width": height if quarter_turn else width,
        "display_height": width if quarter_turn else height,
        "rotation": rotation,
        "video_codec": video.get("codec_name"),
        "pixel_format": video.get("pix_fmt"),
        "color_space": video.get("color_space"),
        "color_transfer": color_transfer,
        "color_primaries": color_primaries,
        "dolby_vision": dolby_vision,
        "hdr": hdr,
        "frame_rate": video.get("r_frame_rate"),
        "has_audio": audio is not None,
        "audio_codec": audio.get("codec_name") if audio else None,
    }


def detect_silence(path: Path, has_audio: bool) -> list[dict[str, float]]:
    if not has_audio:
        return []
    require_tool("ffmpeg")
    result = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-af",
            "silencedetect=noise=-35dB:d=0.35",
            "-f",
            "null",
            "-",
        ],
        check=False,
    )
    starts = [float(value) for value in re.findall(r"silence_start:\s*([0-9.]+)", result.stderr)]
    ends = [float(value) for value in re.findall(r"silence_end:\s*([0-9.]+)", result.stderr)]
    intervals: list[dict[str, float]] = []
    for index, start in enumerate(starts):
        if index < len(ends):
            end = ends[index]
            if end > start:
                intervals.append(
                    {"start": round(start, 3), "end": round(end, 3), "duration": round(end - start, 3)}
                )
    return intervals


def nonsilent_segments(
    source_duration: float, silences: list[dict[str, float]]
) -> list[tuple[float, float]]:
    if not silences:
        return [(0.0, source_duration)]
    cursor = 0.0
    segments: list[tuple[float, float]] = []
    padding = 0.08
    for silence in silences:
        start = max(cursor, silence["start"] + padding)
        end = min(source_duration, silence["end"] - padding)
        if start - cursor >= 0.22:
            segments.append((cursor, start))
        cursor = max(cursor, end)
    if source_duration - cursor >= 0.22:
        segments.append((cursor, source_duration))
    return segments or [(0.0, source_duration)]


def choose_segments(
    source_duration: float,
    silences: list[dict[str, float]],
    target: float,
    explicit_start: float | None,
) -> list[dict[str, float]]:
    if explicit_start is not None:
        start = max(0.0, min(explicit_start, source_duration - target))
        return [{"start": round(start, 3), "end": round(start + target, 3), "duration": round(target, 3)}]
    candidates = nonsilent_segments(source_duration, silences)
    total_clean = sum(end - start for start, end in candidates)
    if total_clean < target:
        start = max(0.0, min(0.35, source_duration - target))
        return [{"start": round(start, 3), "end": round(start + target, 3), "duration": round(target, 3)}]
    best: tuple[float, list[tuple[float, float]]] | None = None
    for index in range(len(candidates)):
        collected: list[tuple[float, float]] = []
        clean = 0.0
        for start, end in candidates[index:]:
            remaining = target - clean
            if remaining <= 0:
                break
            take_end = min(end, start + remaining)
            if take_end - start >= 0.12:
                collected.append((start, take_end))
                clean += take_end - start
            if clean >= target - 0.001:
                span = collected[-1][1] - collected[0][0]
                edge_penalty = 0.25 if collected[0][0] < 0.2 else 0.0
                score = span + 0.18 * (len(collected) - 1) + edge_penalty
                if best is None or score < best[0]:
                    best = (score, collected)
                break
    if best is None:
        start = max(0.0, source_duration - target)
        raw = [(start, source_duration)]
    else:
        raw = best[1]
    result = []
    for start, end in raw:
        result.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(end - start, 3),
            }
        )
    return result


def selected_time_at(segments: list[dict[str, float]], offset: float) -> float:
    remaining = offset
    for segment in segments:
        if remaining <= segment["duration"]:
            return segment["start"] + remaining
        remaining -= segment["duration"]
    return segments[-1]["end"] - 0.02


def create_contact_sheet(
    video: Path,
    segments: list[dict[str, float]],
    target_duration: float,
    destination: Path,
    count: int = 6,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    frames: list[Image.Image] = []
    temp_dir = destination.parent / "_frames"
    temp_dir.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        offset = target_duration * ((index + 0.5) / count)
        source_time = selected_time_at(segments, offset)
        frame_path = temp_dir / f"{index:02d}.jpg"
        run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{source_time:.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-vf",
                "scale=320:-2",
                "-q:v",
                "3",
                "-y",
                str(frame_path),
            ]
        )
        frame = Image.open(frame_path).convert("RGB")
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, 100, 28), fill=(0, 0, 0))
        draw.text((7, 5), f"{offset:.1f}s", fill=(255, 255, 255))
        frames.append(frame.copy())
    columns = 3
    rows = math.ceil(len(frames) / columns)
    cell_w = max(frame.width for frame in frames)
    cell_h = max(frame.height for frame in frames)
    sheet = Image.new("RGB", (cell_w * columns, cell_h * rows), (24, 24, 24))
    for index, frame in enumerate(frames):
        sheet.paste(frame, ((index % columns) * cell_w, (index // columns) * cell_h))
    sheet.save(destination, quality=90)
    for frame_path in temp_dir.glob("*.jpg"):
        frame_path.unlink()
    temp_dir.rmdir()


def cmd_analyze(args: argparse.Namespace) -> None:
    project, config = load_project(args.project)
    fresh, reason = freshness(config, require_approval=True)
    if not fresh:
        die(reason)
    video = Path(config["media"]["video"])
    metadata = video_metadata(video)
    target = float(args.duration or config["timing"]["duration"])
    if not 8.0 <= target <= 12.0:
        die("目标时长必须在 8–12 秒之间")
    if metadata["duration"] + 0.02 < target:
        die(f"原素材只有 {metadata['duration']:.2f} 秒，短于目标 {target:.2f} 秒")
    silences = detect_silence(video, metadata["has_audio"])
    segments = choose_segments(metadata["duration"], silences, target, args.start)
    config["timing"] = timing_for(target)
    config["edit"]["segments"] = segments
    config["analysis"] = {
        "analyzed_at": now_iso(),
        "metadata": metadata,
        "silences": silences,
        "selected_segments": segments,
        "removed_pause_duration": round(
            (segments[-1]["end"] - segments[0]["start"]) - target, 3
        ),
    }
    config["updated_at"] = now_iso()
    save_json(config_path(project), config)
    write_review(project, config)
    sheet = project / "analysis" / "contact-sheet.jpg"
    create_contact_sheet(video, segments, target, sheet)
    print(f"素材分析完成：{sheet}")
    print(f"目标时长：{target:.1f} 秒；选用 {len(segments)} 段")
    for index, segment in enumerate(segments, start=1):
        print(f"  {index}. {segment['start']:.3f}s – {segment['end']:.3f}s")


def color(value: str, alpha: int = 255) -> tuple[int, int, int, int]:
    value = value.lstrip("#")
    if len(value) != 6:
        die(f"颜色格式应为 #RRGGBB：{value}")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4)) + (alpha,)


def find_font(style: dict[str, Any]) -> str:
    for candidate in style["font_candidates"]:
        if Path(candidate).is_file():
            return candidate
    die("找不到可用中文字体，请在 style.font_candidates 中指定字体")


def measured_width(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont
) -> int:
    box = draw.textbbox((0, 0), text, font=font, stroke_width=2)
    return box[2] - box[0]


def balance_paragraph(
    draw: ImageDraw.ImageDraw,
    paragraph: str,
    font: ImageFont.FreeTypeFont,
    width: int,
    line_count: int,
) -> list[str]:
    """把中文短句均匀分行，避免最后一行只剩一两个字。"""
    if line_count <= 1:
        return [paragraph]
    base, remainder = divmod(len(paragraph), line_count)
    sizes = [base + (1 if index < remainder else 0) for index in range(line_count)]
    lines: list[str] = []
    cursor = 0
    for size in sizes:
        lines.append(paragraph[cursor : cursor + size])
        cursor += size
    for index in range(len(lines) - 1):
        while measured_width(draw, lines[index], font) > width and len(lines[index]) > 1:
            moved = lines[index][-1]
            lines[index] = lines[index][:-1]
            lines[index + 1] = moved + lines[index + 1]
        if lines[index + 1] and lines[index + 1][0] in PUNCTUATION:
            lines[index] += lines[index + 1][0]
            lines[index + 1] = lines[index + 1][1:]
    if all(line and measured_width(draw, line, font) <= width for line in lines):
        return lines
    return []


def wrap_chars(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    output: list[str] = []
    for paragraph in normalize_text(text).splitlines():
        paragraph_lines: list[str] = []
        current = ""
        for character in paragraph:
            candidate = current + character
            measured = measured_width(draw, candidate, font)
            if measured <= width or not current:
                current = candidate
                continue
            if character in PUNCTUATION:
                current += character
                continue
            paragraph_lines.append(current)
            current = character
        if current:
            paragraph_lines.append(current)
        balanced = balance_paragraph(
            draw, paragraph, font, width, len(paragraph_lines)
        )
        output.extend(balanced or paragraph_lines)
    return output


def fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: str,
    maximum: int,
    minimum: int,
    width: int,
    max_lines: int,
) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    for size in range(maximum, minimum - 1, -2):
        font = ImageFont.truetype(font_path, size)
        lines = wrap_chars(draw, text, font, width)
        if len(lines) <= max_lines:
            return font, lines
    font = ImageFont.truetype(font_path, minimum)
    lines = wrap_chars(draw, text, font, width)
    if len(lines) > max_lines:
        die(f"文案过长，最小字号仍需 {len(lines)} 行：{text}")
    return font, lines


def line_height(draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont) -> int:
    box = draw.textbbox((0, 0), "企业微信Ag", font=font, stroke_width=2)
    return box[3] - box[1]


def draw_lines(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    shadow: tuple[int, int, int, int],
    gap: int,
) -> int:
    x, y = xy
    height = line_height(draw, font)
    for line in lines:
        draw.text((x + 3, y + 3), line, font=font, fill=shadow, stroke_width=1, stroke_fill=shadow)
        draw.text(
            (x, y),
            line,
            font=font,
            fill=fill,
            stroke_width=1,
            stroke_fill=(255, 255, 255, 80),
        )
        y += height + gap
    return y - gap


def create_layers(project: Path, config: dict[str, Any]) -> dict[str, Any]:
    fresh, reason = freshness(config, require_approval=True)
    if not fresh:
        die(reason)
    copy = config["copy"]["approved"]
    canvas = config["canvas"]
    style = config["style"]
    width, height = int(canvas["width"]), int(canvas["height"])
    font_path = find_font(style)
    scratch = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    scratch_draw = ImageDraw.Draw(scratch)

    title_left = int(style.get("title_left", style["left"]))
    panel_x = int(style.get("panel_left", style["left"]))
    title_x = int(title_left + style["bar_width"] + style["bar_gap"])
    title_width = int(style["title_width"] - style["bar_width"] - style["bar_gap"])
    title_font, title_lines = fit_text(
        scratch_draw,
        copy["title"],
        font_path,
        int(style["title_font_size"]),
        int(style.get("title_min_font_size", style["title_font_size"])),
        title_width,
        int(style.get("title_max_lines", 2)),
    )
    body_width = int(style["panel_width"] - 2 * style["panel_padding_x"])
    body_size = int(style["body_font_size"])
    minimum = int(style["minimum_font_size"])
    panel_y = int(style["panel_top"])
    content_bottom = int(style.get("content_bottom", height - 260))
    solution_max_lines = int(style.get("solution_max_lines", 4))
    value_max_lines = int(style.get("value_max_lines", 3))
    while True:
        body_font = ImageFont.truetype(font_path, body_size)
        solution_lines = wrap_chars(scratch_draw, copy["solution"], body_font, body_width)
        value_lines = wrap_chars(scratch_draw, copy["value"], body_font, body_width)
        body_h = line_height(scratch_draw, body_font)
        solution_h = len(solution_lines) * body_h + max(0, len(solution_lines) - 1) * int(style["body_line_gap"])
        value_h = len(value_lines) * body_h + max(0, len(value_lines) - 1) * int(style["body_line_gap"])
        panel_h = (
            2 * int(style["panel_padding_y"])
            + solution_h
            + int(style["section_gap"])
            + value_h
        )
        fits_lines = (
            len(solution_lines) <= solution_max_lines
            and len(value_lines) <= value_max_lines
        )
        fits_safe_area = panel_y + panel_h <= content_bottom
        if fits_lines and fits_safe_area:
            break
        body_size -= 2
        if body_size < minimum:
            die(
                "解决方案或业务价值触碰安全区；两段正文已同比缩到最小字号，"
                "请先精简文案"
            )

    layers_dir = project / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)
    text_fill = color(style["text_color"])
    shadow = color(style["shadow_color"], int(style["shadow_alpha"]))

    title_image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    title_draw = ImageDraw.Draw(title_image)
    title_top = int(style["title_top"])
    title_bottom = draw_lines(
        title_draw,
        (title_x, title_top),
        title_lines,
        title_font,
        text_fill,
        shadow,
        int(style["title_line_gap"]),
    )
    title_draw.rounded_rectangle(
        (
            title_left,
            title_top - 4,
            int(title_left + style["bar_width"]),
            title_bottom + 8,
        ),
        radius=max(2, int(style["bar_width"]) // 2),
        fill=color(style["accent_color"]),
    )
    title_path = layers_dir / "title.png"
    title_image.save(title_path)

    solution_image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    solution_draw = ImageDraw.Draw(solution_image)
    solution_draw.rounded_rectangle(
        (panel_x, panel_y, panel_x + int(style["panel_width"]), panel_y + panel_h),
        radius=int(style["panel_radius"]),
        fill=color(style["panel_color"], int(style["panel_alpha"])),
    )
    text_x = panel_x + int(style["panel_padding_x"])
    solution_y = panel_y + int(style["panel_padding_y"])
    draw_lines(
        solution_draw,
        (text_x, solution_y),
        solution_lines,
        body_font,
        text_fill,
        shadow,
        int(style["body_line_gap"]),
    )
    solution_path = layers_dir / "solution-panel.png"
    solution_image.save(solution_path)

    value_image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    value_draw = ImageDraw.Draw(value_image)
    value_y = solution_y + solution_h + int(style["section_gap"])
    draw_lines(
        value_draw,
        (text_x, value_y),
        value_lines,
        body_font,
        text_fill,
        shadow,
        int(style["body_line_gap"]),
    )
    value_path = layers_dir / "value.png"
    value_image.save(value_path)

    preview = Image.new("RGBA", (width, height), (46, 50, 52, 255))
    preview.alpha_composite(title_image)
    preview.alpha_composite(solution_image)
    preview.alpha_composite(value_image)
    preview.convert("RGB").save(layers_dir / "preview.jpg", quality=92)

    layout = {
        "generated_at": now_iso(),
        "font": font_path,
        "title_font_size": title_font.size,
        "body_font_size": body_font.size,
        "title_lines": title_lines,
        "solution_lines": solution_lines,
        "value_lines": value_lines,
        "panel": {"x": panel_x, "y": panel_y, "width": int(style["panel_width"]), "height": panel_h},
    }
    save_json(layers_dir / "layout.json", layout)
    return layout


def cmd_layers(args: argparse.Namespace) -> None:
    project, config = load_project(args.project)
    layout = create_layers(project, config)
    print(f"文字图层已生成：{project / 'layers'}")
    print(
        f"标题 {len(layout['title_lines'])} 行 / {layout['title_font_size']}px；"
        f"正文 {layout['body_font_size']}px"
    )


def semantic_text(value: str) -> str:
    return re.sub(r"\s+", "", value)


def display_matches_approved(displayed: str, approved: str) -> bool:
    approved_flat = semantic_text(approved)
    cursor = 0
    lines = [semantic_text(line) for line in displayed.splitlines()]
    for index, line in enumerate(lines):
        if approved_flat[cursor : cursor + len(line)] != line:
            return False
        cursor += len(line)
        if (
            index < len(lines) - 1
            and cursor < len(approved_flat)
            and approved_flat[cursor] in {"，", "、"}
        ):
            cursor += 1
    return cursor == len(approved_flat)


def display_text(value: str | None, approved: str, label: str) -> str:
    if value is None:
        return approved
    displayed = normalize_text(value)
    if not display_matches_approved(displayed, approved):
        die(
            f"{label}显示稿只能增加换行；仅允许在换行处省略一个逗号或顿号，"
            "不能改字"
        )
    return displayed


def cmd_remotion_props(args: argparse.Namespace) -> None:
    project, config = load_project(args.project)
    fresh, reason = freshness(config, require_approval=True)
    if not fresh:
        die(reason)
    approved = config["copy"]["approved"]
    timing = config["timing"]
    output = Path(args.output).expanduser().resolve()
    props = {
        "title": display_text(args.title_display, approved["title"], "标题"),
        "solution": display_text(
            args.solution_display, approved["solution"], "解决方案"
        ),
        "value": display_text(args.value_display, approved["value"], "业务价值"),
        "videoSrc": args.video_src,
        "audioSrc": args.audio_src if config["media"].get("music") else "",
        "backgroundType": config.get("background_type", "person"),
        "durationSeconds": float(timing["duration"]),
        "solutionAt": float(timing["solution_at"]),
        "valueAt": float(timing["value_at"]),
    }
    save_json(output, props)
    print(f"Remotion props 已生成：{output}")


def build_trim_filters(
    segments: list[dict[str, float]], keep_audio: bool
) -> tuple[list[str], str, str | None]:
    filters: list[str] = []
    video_labels = []
    audio_labels = []
    for index, segment in enumerate(segments):
        filters.append(
            f"[0:v]trim=start={segment['start']}:end={segment['end']},"
            f"setpts=PTS-STARTPTS[vcut{index}]"
        )
        video_labels.append(f"[vcut{index}]")
        if keep_audio:
            filters.append(
                f"[0:a]atrim=start={segment['start']}:end={segment['end']},"
                f"asetpts=PTS-STARTPTS[acut{index}]"
            )
            audio_labels.append(f"[acut{index}]")
    if len(segments) == 1:
        video_label = "vcut0"
        audio_label = "acut0" if keep_audio else None
    else:
        filters.append(
            "".join(video_labels) + f"concat=n={len(segments)}:v=1:a=0[vjoined]"
        )
        video_label = "vjoined"
        audio_label = None
        if keep_audio:
            filters.append(
                "".join(audio_labels) + f"concat=n={len(segments)}:v=0:a=1[ajoined]"
            )
            audio_label = "ajoined"
    return filters, video_label, audio_label


def cmd_background(args: argparse.Namespace) -> None:
    require_tool("ffmpeg")
    project, config = load_project(args.project)
    fresh, reason = freshness(config, require_approval=True)
    if not fresh:
        die(reason)
    if not config.get("analysis"):
        die("尚未分析素材，请先运行 analyze")

    video = Path(config["media"]["video"])
    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    duration = float(config["timing"]["duration"])
    segments = config["edit"].get("segments") or config["analysis"]["selected_segments"]
    metadata = config["analysis"]["metadata"]
    filters, video_label, _ = build_trim_filters(segments, False)
    canvas_w = int(config["canvas"]["width"])
    canvas_h = int(config["canvas"]["height"])
    fps = int(config["canvas"]["fps"])
    focal_x = float(config["edit"].get("focal_x", 0.5))
    focal_y = float(config["edit"].get("focal_y", 0.5))
    filters.append(
        f"[{video_label}]fps={fps},"
        f"scale={canvas_w}:{canvas_h}:force_original_aspect_ratio=increase,"
        f"crop={canvas_w}:{canvas_h}:(iw-{canvas_w})*{focal_x}:(ih-{canvas_h})*{focal_y},"
        "setsar=1,format=yuv420p[vout]"
    )
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video),
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[vout]",
        "-an",
        "-t",
        f"{duration:.3f}",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-map_metadata",
        "-1",
        str(output),
    ]
    run(command)
    output_metadata = video_metadata(output)
    if (
        output_metadata["width"] != canvas_w
        or output_metadata["height"] != canvas_h
    ):
        die(
            "背景视频尺寸不正确："
            f"{output_metadata['width']}x{output_metadata['height']}"
        )
    hdr_mode = "preserve_for_remotion" if metadata.get("hdr") else "sdr"
    config["preprocess"] = {
        "processed_at": now_iso(),
        "output": str(output),
        "hdr_mode": hdr_mode,
        "source_metadata": metadata,
        "output_metadata": output_metadata,
    }
    config["updated_at"] = now_iso()
    save_json(config_path(project), config)
    print(f"Remotion 背景视频已生成：{output}")
    print(
        f"规格：{output_metadata['width']}x{output_metadata['height']} / "
        f"{output_metadata['frame_rate']} / {output_metadata['video_codec']}"
    )
    if metadata.get("hdr"):
        print(
            "提示：检测到 Dolby Vision/HLG/PQ 素材。当前已保留 HDR 色彩标记交给 "
            "Remotion/Chromium 色彩管理；必须检查最亮代表帧，并确认最终成片为 SDR。"
        )


def cmd_render(args: argparse.Namespace) -> None:
    require_tool("ffmpeg")
    project, config = load_project(args.project)
    fresh, reason = freshness(config, require_approval=True)
    if not fresh:
        die(reason)
    if not config.get("analysis"):
        die("尚未分析素材，请先运行 analyze")
    layer_files = [
        project / "layers" / "title.png",
        project / "layers" / "solution-panel.png",
        project / "layers" / "value.png",
    ]
    if not all(path.is_file() for path in layer_files):
        create_layers(project, config)
    video = Path(config["media"]["video"])
    music = Path(config["media"]["music"]) if config["media"].get("music") else None
    output = Path(args.output).expanduser().resolve() if args.output else project / "output.mp4"
    output.parent.mkdir(parents=True, exist_ok=True)
    duration = float(config["timing"]["duration"])
    segments = config["edit"].get("segments") or config["analysis"]["selected_segments"]
    metadata = config["analysis"]["metadata"]
    keep_audio = (
        config["edit"].get("source_audio_mode") == "keep" and metadata.get("has_audio")
    )

    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video)]
    for layer in layer_files:
        command.extend(["-loop", "1", "-framerate", str(config["canvas"]["fps"]), "-i", str(layer)])
    music_index = None
    if music:
        music_index = 4
        command.extend(["-stream_loop", "-1", "-i", str(music)])

    filters, video_label, source_audio_label = build_trim_filters(segments, keep_audio)
    canvas_w = int(config["canvas"]["width"])
    canvas_h = int(config["canvas"]["height"])
    focal_x = float(config["edit"].get("focal_x", 0.5))
    focal_y = float(config["edit"].get("focal_y", 0.5))
    filters.append(
        f"[{video_label}]scale={canvas_w}:{canvas_h}:force_original_aspect_ratio=increase,"
        f"crop={canvas_w}:{canvas_h}:(iw-{canvas_w})*{focal_x}:(ih-{canvas_h})*{focal_y},"
        f"setsar=1[base]"
    )
    filters.extend(
        [
            "[1:v]format=rgba[title]",
            "[2:v]format=rgba[solution]",
            "[3:v]format=rgba[value]",
            f"[base][title]overlay=0:0:eof_action=pass:enable='gte(t,{config['timing']['title_at']})'[v1]",
            f"[v1][solution]overlay=0:0:eof_action=pass:enable='gte(t,{config['timing']['solution_at']})'[v2]",
            f"[v2][value]overlay=0:0:eof_action=pass:enable='gte(t,{config['timing']['value_at']})'[vout]",
        ]
    )

    audio_map: str | None = None
    if music_index is not None:
        fade_out_start = max(0.0, duration - 0.7)
        filters.append(
            f"[{music_index}:a]atrim=duration={duration},asetpts=PTS-STARTPTS,"
            f"loudnorm=I=-20:TP=-2:LRA=7,volume={float(config['edit'].get('music_volume', 0.22))},"
            f"afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out_start}:d=0.7[bgm]"
        )
        if keep_audio and source_audio_label:
            filters.append(
                f"[{source_audio_label}]atrim=duration={duration},volume=1.0[srca]"
            )
            filters.append("[srca][bgm]amix=inputs=2:duration=first:dropout_transition=0[aout]")
        else:
            filters.append("[bgm]anull[aout]")
        audio_map = "[aout]"
    elif keep_audio and source_audio_label:
        filters.append(f"[{source_audio_label}]atrim=duration={duration}[aout]")
        audio_map = "[aout]"

    command.extend(["-filter_complex", ";".join(filters), "-map", "[vout]"])
    if audio_map:
        command.extend(["-map", audio_map, "-c:a", "aac", "-b:a", "192k"])
    else:
        command.append("-an")
    command.extend(
        [
            "-t",
            f"{duration:.3f}",
            "-r",
            str(config["canvas"]["fps"]),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    run(command)
    config["output"] = {"path": str(output), "rendered_at": now_iso()}
    config["updated_at"] = now_iso()
    save_json(config_path(project), config)
    print(f"渲染完成：{output}")


def create_verify_sheet(
    video: Path, timing: dict[str, float], destination: Path
) -> None:
    moments = [
        ("首帧", 0.2),
        ("方案", min(timing["duration"] - 0.2, timing["solution_at"] + 0.2)),
        ("价值", min(timing["duration"] - 0.2, timing["value_at"] + 0.2)),
        ("结尾", timing["duration"] - 0.25),
    ]
    destination.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    for index, (label, moment) in enumerate(moments):
        path = destination.parent / f"_verify-{index}.jpg"
        run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{moment:.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-vf",
                "scale=360:-2",
                "-q:v",
                "2",
                "-y",
                str(path),
            ]
        )
        frame = Image.open(path).convert("RGB")
        draw = ImageDraw.Draw(frame)
        draw.rectangle((0, 0, 130, 34), fill=(0, 0, 0))
        draw.text((8, 7), f"{label} {moment:.1f}s", fill=(255, 255, 255))
        frames.append((path, frame.copy()))
    sheet = Image.new("RGB", (frames[0][1].width * 4, frames[0][1].height), (0, 0, 0))
    for index, (_, frame) in enumerate(frames):
        sheet.paste(frame, (index * frame.width, 0))
    sheet.save(destination, quality=92)
    for path, _ in frames:
        path.unlink()


def cmd_verify(args: argparse.Namespace) -> None:
    project, config = load_project(args.project)
    video = (
        Path(args.video).expanduser().resolve()
        if args.video
        else Path((config.get("output") or {}).get("path", ""))
    )
    if not video.is_file():
        die("找不到待质检视频，请用 --video 指定")
    meta = video_metadata(video)
    fresh, fresh_reason = freshness(config, require_approval=True)
    expected_audio = bool(config["media"].get("music")) or (
        config["edit"].get("source_audio_mode") == "keep"
        and config["analysis"]["metadata"].get("has_audio")
    )
    source_hdr = bool(
        (config.get("analysis") or {}).get("metadata", {}).get("hdr")
    )
    checks = {
        "copy_approval_fresh": {"pass": fresh, "detail": fresh_reason},
        "duration_8_to_12_seconds": {
            "pass": 7.95 <= meta["duration"] <= 12.1,
            "detail": meta["duration"],
        },
        "vertical_9_by_16": {
            "pass": meta["width"] * 16 == meta["height"] * 9,
            "detail": f"{meta['width']}x{meta['height']}",
        },
        "resolution_1080x1920": {
            "pass": meta["width"] == 1080 and meta["height"] == 1920,
            "detail": f"{meta['width']}x{meta['height']}",
        },
        "full_card_hold_at_least_3_seconds": {
            "pass": config["timing"]["full_card_hold"] >= 3.0,
            "detail": config["timing"]["full_card_hold"],
        },
        "audio_present_when_expected": {
            "pass": (not expected_audio) or meta["has_audio"],
            "detail": meta["has_audio"],
        },
        "final_is_sdr_when_source_is_hdr": {
            "pass": (not source_hdr) or (not meta.get("hdr")),
            "detail": {
                "source_hdr": source_hdr,
                "final_hdr": bool(meta.get("hdr")),
                "final_transfer": meta.get("color_transfer"),
            },
        },
    }
    verify_dir = project / "verify"
    verify_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "verified_at": now_iso(),
        "video": str(video),
        "metadata": meta,
        "checks": checks,
        "manual_checks": [
            "文字无错字、溢出、不自然断行",
            "标题、方案、业务价值依次出现且出现后保留",
            "人物构图自然，文字不遮挡关键面部",
            "没有全画面暗色蒙层",
            "背景音乐音量不干扰阅读",
            "HDR/Dolby Vision 素材的最亮画面不过曝、不发灰，最终成片为 SDR",
        ],
        "automatic_pass": all(item["pass"] for item in checks.values()),
    }
    save_json(verify_dir / "report.json", report)
    create_verify_sheet(video, config["timing"], verify_dir / "contact-sheet.jpg")
    print(f"自动质检：{'通过' if report['automatic_pass'] else '未通过'}")
    print(f"报告：{verify_dir / 'report.json'}")
    print(f"目检图：{verify_dir / 'contact-sheet.jpg'}")
    if not report["automatic_pass"]:
        raise SystemExit(2)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    prepare = commands.add_parser("prepare", help="从文案源文件建立单条视频项目")
    prepare.add_argument("--source", required=True)
    prepare.add_argument("--id", required=True)
    prepare.add_argument("--video", required=True)
    prepare.add_argument("--music")
    prepare.add_argument(
        "--background-type",
        choices=("person", "screen"),
        default="person",
        help="人物工作场景用 person；电脑、物品或空镜用 screen",
    )
    prepare.add_argument("--project", required=True)
    prepare.add_argument("--force", action="store_true")
    prepare.set_defaults(func=cmd_prepare)

    propose = commands.add_parser("propose", help="保存待确认的微调建议")
    propose.add_argument("--project", required=True)
    propose.add_argument("--title")
    propose.add_argument("--solution")
    propose.add_argument("--value")
    propose.add_argument("--reason")
    propose.set_defaults(func=cmd_propose)

    review = commands.add_parser("review", help="输出原文与建议稿差异")
    review.add_argument("--project", required=True)
    review.set_defaults(func=cmd_review)

    approve = commands.add_parser("approve", help="明确确认发布文案")
    approve.add_argument("--project", required=True)
    approve.add_argument("--yes", action="store_true")
    approve.add_argument("--reviewer")
    approve.add_argument("--note")
    approve.set_defaults(func=cmd_approve)

    analyze = commands.add_parser("analyze", help="分析素材并选择 8–12 秒片段")
    analyze.add_argument("--project", required=True)
    analyze.add_argument("--duration", type=float)
    analyze.add_argument("--start", type=float)
    analyze.set_defaults(func=cmd_analyze)

    background = commands.add_parser(
        "background", help="把已选片段标准化为 Remotion 背景视频"
    )
    background.add_argument("--project", required=True)
    background.add_argument("--output", required=True)
    background.set_defaults(func=cmd_background)

    layers = commands.add_parser("layers", help="生成三段式透明 PNG 图层")
    layers.add_argument("--project", required=True)
    layers.set_defaults(func=cmd_layers)

    remotion_props = commands.add_parser(
        "remotion-props", help="从已确认文案生成 Remotion 输入参数"
    )
    remotion_props.add_argument("--project", required=True)
    remotion_props.add_argument("--output", required=True)
    remotion_props.add_argument("--title-display")
    remotion_props.add_argument("--solution-display")
    remotion_props.add_argument("--value-display")
    remotion_props.add_argument("--video-src", default="background.mp4")
    remotion_props.add_argument("--audio-src", default="bgm.mp3")
    remotion_props.set_defaults(func=cmd_remotion_props)

    render = commands.add_parser("render", help="渲染竖版视频")
    render.add_argument("--project", required=True)
    render.add_argument("--output")
    render.set_defaults(func=cmd_render)

    verify = commands.add_parser("verify", help="自动质检并生成目检图")
    verify.add_argument("--project", required=True)
    verify.add_argument("--video")
    verify.set_defaults(func=cmd_verify)
    return root


def main() -> None:
    args = parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

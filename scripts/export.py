"""Convert a Demo List NDJSON export to the static frontend dataset."""
import argparse
import json
import re
from pathlib import Path

BASE = "https://scnwi7b7vg8i.feishu.cn/wiki/T1zzwnMjSip9VOkn7OBclfUDnQf?table=tblroGjlogbfG4ff&view=vewcRtYgNr"
FLAGS = {
    "rtc": "是否加入RTC(改良训练版本）",
    "finetune": "是否 finetune",
    "rl": "是否 RL 后训练",
    "harness": "harness（CaP/RUA)",
    "bspline": "B-Spline Policy",
    "smooth": "RL 控制丝滑提速",
}


def number(value, suffix):
    if value is None:
        return None
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:" + suffix + r")?\s*", str(value))
    return float(match[1]) if match else None


def convert(row):
    sr = row["成功率SR %"]
    duration = row["demo平均完成时间"]
    jerk = next(v for k, v in row.items() if k.startswith("平滑性"))
    parts = re.split(r"[,，、]", jerk or "")
    ratios = [number(x, "[%％]") for x in parts] if len(parts) == 3 else [None] * 3
    return {
        "id": row["record_id"], "name": row["任务"],
        "descriptionZh": row["任务详细描述（中文）"], "descriptionEn": row["任务详细描述（英文）"],
        "machines": row["机器编号"] or [], "stage": row["阶段"] or [], "model": row["所用模型"],
        "owners": [p["name"] for p in row["负责人"] or []],
        "flags": {k: row[v] for k, v in FLAGS.items()},
        "metrics": {"successPct": number(sr, "[%％]"), "completionSeconds": number(duration, "s|秒"),
                    "jerkPct": dict(zip(("rms", "p95", "peak"), ratios)),
                    "raw": {"success": sr, "time": duration, "jerk": jerk}},
        "videos": {k: [v["name"] for v in row[col] or []]
                   for k, col in (("demo", "demo 视频"), ("codePolicy", "code policy demo视频"))},
        "sourceUrl": BASE + "&record=" + row["record_id"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ndjson", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.ndjson.read_text().splitlines() if line.strip()]
    demos = [convert(r) for r in rows if (r["任务"] or "").strip()]
    result = {"sourceRowCount": len(rows), "demos": demos}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")

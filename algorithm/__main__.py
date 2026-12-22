"""Run the action-based planner from a local JSON file."""
import argparse
import json
from datetime import datetime
from pathlib import Path

from . import plan, replan
from .solver import DEFAULT_STRATEGY


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description="训练排程算法演示")
    parser.add_argument("input", type=Path, help="排程输入 JSON")
    parser.add_argument("--reference", type=Path, help="上次生成的完整结果，用于重排")
    parser.add_argument("--output", type=Path, help="保存完整结果 JSON")
    parser.add_argument("--strategy", choices=["weighted", "legacy"], default=DEFAULT_STRATEGY,
                        help="两阶段综合评分或旧版逐项优化")
    args = parser.parse_args()
    try:
        raw = read(args.input)
        result = (replan(raw, read(args.reference), strategy=args.strategy) if args.reference
                  else plan(raw, strategy=args.strategy))
        if args.output:
            if args.output.resolve() in {p.resolve() for p in (args.input, args.reference) if p}:
                parser.error("输出文件不能覆盖输入或参照计划。")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(f"无法生成计划，{exc}")

    print("求解状态", result["status"], "  候选安排", result["candidate_count"])
    for s in result["plan"]:
        t = datetime.fromisoformat(s["start"])
        weekday = "一二三四五六日"[t.weekday()]
        print(f"{t:%m/%d} 周{weekday}  {t:%H:%M}–{s['training_end'][11:]}  {s['label']}")
        print("  " + "、".join(a["name"] for a in s["exercises"]))
    freq = result["parameters"]["frequency"]
    print(f"理论容量 {freq['weekly_capacity']} 场  最少覆盖 {freq['minimum_sessions']} 场"
          f"  自动频次参考 {freq['lower']}–{freq['upper']} 次/周")
    for part, names in result["selection"]["offered"].items():
        print("计划后推荐", part, "、".join(names))
    m = result["metrics"]
    print(f"覆盖缺口 D={m['D']}  天数缺口 U={m['U']}  偏好惩罚 P={m['P']}  "
          f"搭配得分 Q={m['Q']}  近期负荷惩罚 B={m['B']}")
    if "scoring" in result:
        print(f"频次不足 E−={m['E_minus']}  超额平方和 E+={m['E_plus']}  "
              f"累计逾期 H={m['H']:.4f}  小部位单练 S0={m['S0']}  可组合单练 S1={m['S1']}")
    else:
        print(f"频次偏差 E={m['E']}  频次差异 F={m['F']}")
    scope = "自然日" if "scoring" in result else "周内"
    print(f"间隔偏差 G={m['G']}  {scope}连练 C={m['C']}  跨周日期差异 R={m['R']}")
    if "scoring" in result:
        score = result["scoring"]
        print(f"加权覆盖缺口 {score['coverage']:.4f}  综合成本 {score['quality']:.4f}")
        print("各项成本", "  ".join(f"{k}={v:.4f}" for k, v in score["components"].items() if v))
        print("阶段", "  ".join(f"{r['objective']} {r['status']}" for r in result["layers"]))
    if args.reference:
        print(f"改动量 M={m['M']}  移出 {len(m['removed'])} 次  排入 {len(m['added'])} 次")
    print(f"预计剩余占用 {m['T']} 分钟")


if __name__ == "__main__":
    main()

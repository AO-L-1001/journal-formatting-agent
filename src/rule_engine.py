
import json
import math
import unicodedata

from pathlib import Path

from src.footnote_analyzer import 分析脚注


支持的脚注规则 = {
    "中文字体",
    "西文字体",
    "字号_pt",
}


字体别名表 = {
    "宋体": "simsun",
    "新宋体": "nsimsun",
    "黑体": "simhei",
    "楷体": "kaiti",
    "仿宋": "fangsong",
    "微软雅黑": "microsoft yahei",
}


def 标准化字体名称(字体):
    """统一字体名称及常见中英文别名。"""

    if 字体 is None:
        return None

    名称 = unicodedata.normalize(
        "NFKC", 字体
    ).strip().casefold()

    return 字体别名表.get(名称, 名称)


def 验证规则(规则):
    """检查规则结构及属性值是否合法。"""

    if not isinstance(规则, dict):
        raise ValueError("期刊规则必须为 JSON 对象")

    if not isinstance(规则.get("期刊名称"), str):
        raise ValueError("规则缺少有效的期刊名称")

    脚注规则 = 规则.get("脚注")

    if not isinstance(脚注规则, dict):
        raise ValueError("规则缺少有效的脚注配置")

    for 属性, 要求值 in 脚注规则.items():

        if 属性 not in 支持的脚注规则:
            raise ValueError(f"暂不支持的规则：{属性}")

        if 要求值 is None:
            continue

        if 属性 == "字号_pt":

            if (
                    isinstance(要求值, bool)
                    or not isinstance(要求值, (int, float))
                    or not math.isfinite(要求值)
                    or 要求值 <= 0
            ):
                raise ValueError("字号必须为有效正数")

        elif (
                not isinstance(要求值, str)
                or not 要求值.strip()
        ):
            raise ValueError(f"{属性}必须为有效字体名称")


def 加载期刊规则(规则路径):
    """读取并验证期刊 JSON 规则文件。"""

    路径 = Path(规则路径)

    if not 路径.is_file():
        raise FileNotFoundError(
            f"找不到规则文件：{路径}"
        )

    with 路径.open("r", encoding="utf-8") as 文件:
        规则 = json.load(文件)

    验证规则(规则)

    return 规则


def 判断格式(属性, 实际值, 要求值):
    """返回单项格式的检查状态。"""

    if 要求值 is None:
        return "不检查"

    if 实际值 is None:
        return "无法判断"

    if 属性 in ("中文字体", "西文字体"):

        符合 = (
                标准化字体名称(实际值)
                == 标准化字体名称(要求值)
        )

    elif 属性 == "字号_pt":

        符合 = 实际值 == 要求值

    else:
        raise ValueError(f"暂不支持的规则：{属性}")

    return "符合" if 符合 else "不符合"


def 判断文字类型(文字):
    """判断文字是否包含汉字或拉丁字母。"""

    包含中文 = False
    包含西文 = False

    for 字符 in 文字:

        名称 = unicodedata.name(字符, "")

        if (
                名称.startswith("CJK UNIFIED IDEOGRAPH")
                or 名称.startswith(
            "CJK COMPATIBILITY IDEOGRAPH"
        )
        ):
            包含中文 = True

        if (
                字符.isalpha()
                and "LATIN" in 名称
        ):
            包含西文 = True

    return {
        "中文字体": 包含中文,
        "西文字体": 包含西文,
    }


def 检查脚注格式(脚注分析结果, 脚注规则):
    """逐个文字片段执行脚注格式检查。"""

    检查结果 = []

    for 脚注 in 脚注分析结果:

        for 段落 in 脚注["段落"]:

            for 片段序号, 片段 in enumerate(
                    段落["文字片段"], start=1
            ):

                文字 = 片段["文字"]

                if not 文字.strip():
                    continue

                文字类型 = 判断文字类型(文字)

                for 属性, 要求值 in 脚注规则.items():

                    if 要求值 is None:
                        continue

                    if (
                            属性 in 文字类型
                            and not 文字类型[属性]
                    ):
                        continue

                    实际值 = 片段.get(属性)

                    状态 = 判断格式(
                        属性,
                        实际值,
                        要求值,
                    )

                    检查结果.append({
                        "脚注序号": 脚注["脚注序号"],
                        "Word内部ID": 脚注["Word内部ID"],
                        "段落序号": 段落["段落序号"],
                        "文字片段序号": 片段序号,
                        "文字": 文字,
                        "检查项目": 属性,
                        "实际值": 实际值,
                        "要求值": 要求值,
                        "检查状态": 状态,
                    })

    return 检查结果


def 生成检查统计(检查结果):
    """统计符合、不符合及无法判断的检查项。"""

    统计 = {
        "检查总数": len(检查结果),
        "符合数量": 0,
        "不符合数量": 0,
        "无法判断数量": 0,
    }

    for 记录 in 检查结果:

        状态 = 记录["检查状态"]

        if 状态 == "符合":
            统计["符合数量"] += 1

        elif 状态 == "不符合":
            统计["不符合数量"] += 1

        elif 状态 == "无法判断":
            统计["无法判断数量"] += 1

    已判断数量 = (
            统计["符合数量"]
            + 统计["不符合数量"]
    )

    if 已判断数量:

        统计["已判断项目符合率"] = round(
            统计["符合数量"] / 已判断数量,
            4,
            )

    else:
        统计["已判断项目符合率"] = None

    return 统计


def 检查文档(文件路径, 规则路径):
    """按照指定期刊规则检查文档脚注格式。"""

    规则 = 加载期刊规则(规则路径)

    脚注结果 = 分析脚注(文件路径)

    检查结果 = 检查脚注格式(
        脚注结果,
        规则["脚注"],
    )

    return {
        "文档名称": Path(文件路径).name,
        "期刊名称": 规则["期刊名称"],
        "规则版本": 规则.get("规则版本"),
        "规则来源": 规则.get("规则来源"),
        "脚注数量": len(脚注结果),
        "检查统计": 生成检查统计(检查结果),
        "不符合项目": [
            记录 for 记录 in 检查结果
            if 记录["检查状态"] == "不符合"
        ],
        "无法判断项目": [
            记录 for 记录 in 检查结果
            if 记录["检查状态"] == "无法判断"
        ],
        "全部检查结果": 检查结果,
    }


if __name__ == "__main__":

    报告 = 检查文档(
        "examples/footnote_test.docx",
        "rules/footnote_demo.json",
    )

    输出路径 = Path(
        "output/footnote_check_report.json"
    )

    输出路径.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with 输出路径.open(
            "w", encoding="utf-8"
    ) as 文件:

        json.dump(
            报告,
            文件,
            ensure_ascii=False,
            indent=4,
        )

    print(json.dumps(
        报告["检查统计"],
        ensure_ascii=False,
        indent=4,
    ))

    print(f"检查报告已生成：{输出路径}")

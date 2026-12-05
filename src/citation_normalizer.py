
import json
import re

from datetime import date
from pathlib import Path


支持的页码格式 = {
    "25页-30页",
    "第25—30页",
    "pp. 25–30",
}

支持的日期格式 = {
    "YYYY-MM-DD",
    "YYYY年M月D日",
}


# 匹配具有明确页码标识的文本。
页码表达式 = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?:pp?\.?\s*(?P<a>[0-9]+)"
    r"(?:\s*[-–—−－]\s*(?P<b>[0-9]+))?"
    r"(?![0-9A-Za-z./\-–—−－])"
    r"|第\s*(?P<c>[0-9]+)"
    r"(?:\s*[-–—−－]\s*(?P<d>[0-9]+))?\s*页"
    r"|(?P<e>[0-9]+)\s*页"
    r"(?:\s*[-–—−－]\s*(?P<f>[0-9]+)\s*页)?)",
    re.IGNORECASE,
)


# 只匹配包含年、月、日的完整日期。
日期表达式 = re.compile(
    r"(?<![0-9])"
    r"(?P<year>[0-9]{4})"
    r"(?:年(?P<cn_month>[0-9]{1,2})月"
    r"(?P<cn_day>[0-9]{1,2})日"
    r"|(?P<sep>[-/])"
    r"(?P<num_month>[0-9]{1,2})"
    r"(?P=sep)"
    r"(?P<num_day>[0-9]{1,2}))"
    r"(?![0-9])"
)


# 仅处理两个汉字或中文书名号之间的英文逗号。
中文逗号表达式 = re.compile(
    r"(?<=[\u4e00-\u9fff》])"
    r"[ \t]*,[ \t]*"
    r"(?=[\u4e00-\u9fff《])"
)


def 验证引注规则(规则):
    """验证引注文本规则是否合法。"""

    if not isinstance(规则, dict):
        raise ValueError("引注规则必须为字典")

    支持的规则 = {
        "页码格式",
        "日期格式",
        "中文逗号",
    }

    未知规则 = set(规则) - 支持的规则

    if 未知规则:
        raise ValueError(
            f"不支持的引注规则：{sorted(未知规则)}"
        )

    for 名称, 支持范围 in (
            ("页码格式", 支持的页码格式),
            ("日期格式", 支持的日期格式),
    ):
        值 = 规则.get(名称)

        if 值 is not None:
            if (
                    not isinstance(值, str)
                    or 值 not in 支持范围
            ):
                raise ValueError(f"不支持的{名称}：{值}")

    中文逗号 = 规则.get("中文逗号")

    if (
            中文逗号 is not None
            and not isinstance(中文逗号, bool)
    ):
        raise ValueError("中文逗号规则必须为布尔值")


def 格式化页码(起始页, 终止页, 格式):
    """按照指定模板生成页码表达。"""

    if 格式 == "25页-30页":

        if 终止页 is None:
            return f"{起始页}页"

        return f"{起始页}页-{终止页}页"

    if 格式 == "第25—30页":

        if 终止页 is None:
            return f"第{起始页}页"

        return f"第{起始页}—{终止页}页"

    if 格式 == "pp. 25–30":

        if 终止页 is None:
            return f"p. {起始页}"

        return f"pp. {起始页}–{终止页}"

    raise ValueError(f"未知页码格式：{格式}")


def 规范化引注(原始文本, 规则):
    """按照明确规则转换引注，并记录修改与待确认事项。"""

    if not isinstance(原始文本, str):
        raise TypeError("引注内容必须为字符串")

    验证引注规则(规则)

    修改记录 = []
    待确认事项 = []
    文本 = 原始文本

    def 记录修改(类型, 修改前, 修改后):

        if 修改前 != 修改后:
            修改记录.append({
                "修改类型": 类型,
                "修改前": 修改前,
                "修改后": 修改后,
            })

        return 修改后

    def 处理页码(匹配):

        起始页 = (
                匹配.group("a")
                or 匹配.group("c")
                or 匹配.group("e")
        )

        终止页 = (
                匹配.group("b")
                or 匹配.group("d")
                or 匹配.group("f")
        )

        原文 = 匹配.group(0)

        if (
                终止页 is not None
                and int(起始页) > int(终止页)
        ):
            待确认事项.append({
                "类型": "页码异常",
                "原文": 原文,
                "原因": "起始页大于终止页",
            })

            return 原文

        新文本 = 格式化页码(
            起始页,
            终止页,
            规则["页码格式"],
        )

        return 记录修改(
            "页码格式",
            原文,
            新文本,
        )

    def 处理日期(匹配):

        原文 = 匹配.group(0)

        年 = int(匹配.group("year"))

        月 = int(
            匹配.group("cn_month")
            or 匹配.group("num_month")
        )

        日 = int(
            匹配.group("cn_day")
            or 匹配.group("num_day")
        )

        try:
            日期 = date(年, 月, 日)

        except ValueError:
            待确认事项.append({
                "类型": "日期异常",
                "原文": 原文,
                "原因": "日期不合法",
            })

            return 原文

        if 规则["日期格式"] == "YYYY-MM-DD":
            新文本 = 日期.isoformat()

        else:
            新文本 = f"{年:04d}年{月}月{日}日"

        return 记录修改(
            "日期格式",
            原文,
            新文本,
        )



    def 处理逗号(匹配):

        return 记录修改(
            "标点符号",
            匹配.group(0),
            "，",
        )

    # 本阶段保护书名号和常见引号内的原始内容。
    保护表达式 = re.compile(
        r"《[^》]*》|“[^”]*”|「[^」]*」"
        r'|"[^"]*"'
        r"|https?://[^\s，。；<>]+"
        r"|10\.[0-9]{4,9}/[^\s，。；<>]+"
    )

    def 处理普通文本(片段):

        if 规则.get("页码格式") is not None:
            片段 = 页码表达式.sub(
                处理页码, 片段
            )

        if 规则.get("日期格式") is not None:
            片段 = 日期表达式.sub(
                处理日期, 片段
            )

        return 片段

    片段列表 = []
    当前位置 = 0

    for 匹配 in 保护表达式.finditer(文本):

        片段列表.append(
            处理普通文本(
                文本[当前位置:匹配.start()]
            )
        )

        片段列表.append(匹配.group(0))
        当前位置 = 匹配.end()

    片段列表.append(
        处理普通文本(文本[当前位置:])
    )

    文本 = "".join(片段列表)

    # 标点也不能在受保护的内容内部修改。
    if 规则.get("中文逗号") is True:

        保护范围 = [
            (匹配.start(), 匹配.end())
            for 匹配 in 保护表达式.finditer(文本)
        ]

        def 安全处理逗号(匹配):

            for 起点, 终点 in 保护范围:

                if 匹配.start() < 终点 and 匹配.end() > 起点:
                    return 匹配.group(0)

            return 处理逗号(匹配)

        文本 = 中文逗号表达式.sub(
            安全处理逗号,
            文本,
        )

    return {
        "原始文本": 原始文本,
        "规范化文本": 文本,
        "是否修改": 原始文本 != 文本,
        "修改数量": len(修改记录),
        "修改记录": 修改记录,
        "待确认事项": 待确认事项,
    }


def 加载引注规则(规则路径):
    """读取并验证引注规则文件。"""

    路径 = Path(规则路径)

    with 路径.open("r", encoding="utf-8") as 文件:
        内容 = json.load(文件)

    if (
            not isinstance(内容, dict)
            or "引注文本" not in 内容
    ):
        raise ValueError("缺少引注文本规则")

    规则 = 内容["引注文本"]

    验证引注规则(规则)

    return 规则


def 按规则规范化引注(原始文本, 规则路径):
    """供统一工具接口调用的引注规范化函数。"""

    规则 = 加载引注规则(规则路径)

    return 规范化引注(原始文本, 规则)


if __name__ == "__main__":

    结果 = 按规则规范化引注(
        "2025年发布的《xxx》，宋文，pp25-30",
        "rules/citation_demo.json",
    )

    print(json.dumps(
        结果,
        ensure_ascii=False,
        indent=4,
    ))

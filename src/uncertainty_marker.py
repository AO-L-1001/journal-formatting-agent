
import json
import os
import tempfile

from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from src.footnote_analyzer import NS, 属性名
from src.footnote_formatter import 解析脚注XML

from src.citation_replacer import (
    获取段落文字,
    建立文字映射,
    设置节点文字,
)


标记颜色 = "FF0000"


def 设置红色(文字节点):
    """将指定 Run 设置为红色，保留其他格式。"""

    文字属性 = 文字节点.find("w:rPr", NS)

    if 文字属性 is None:

        文字属性 = etree.Element(
            属性名("rPr")
        )

        文字节点.insert(0, 文字属性)

    颜色节点 = 文字属性.find("w:color", NS)

    if 颜色节点 is None:

        颜色节点 = etree.Element(
            属性名("color")
        )

        后续标签 = {
            属性名(标签)
            for 标签 in (
                "spacing", "w", "kern",
                "position", "sz", "szCs",
                "highlight", "u", "effect",
                "bdr", "shd", "fitText",
                "vertAlign", "rtl", "cs",
                "em", "lang", "eastAsianLayout",
                "specVanish", "oMath",
                "rPrChange",
            )
        }

        for 索引, 节点 in enumerate(文字属性):

            if 节点.tag in 后续标签:

                文字属性.insert(
                    索引, 颜色节点
                )

                break

        else:
            文字属性.append(颜色节点)

    # 清除可能覆盖显式红色的主题颜色。
    for 字段 in (
            "themeColor",
            "themeTint",
            "themeShade",
    ):
        颜色节点.attrib.pop(
            属性名(字段), None
        )

    颜色节点.set(
        属性名("val"), 标记颜色
    )


def 拆分并标红Run(文字节点, 起点, 终点):
    """拆分 Run，仅标红指定范围内的文字。"""

    文本节点 = 文字节点.find("w:t", NS)

    if 文本节点 is None:
        raise ValueError("目标 Run 没有普通文字")

    原文 = 文本节点.text or ""

    if not 0 <= 起点 < 终点 <= len(原文):
        raise ValueError("标红范围不合法")

    左侧文字 = 原文[:起点]
    目标文字 = 原文[起点:终点]
    右侧文字 = 原文[终点:]

    父节点 = 文字节点.getparent()

    if 父节点 is None:
        raise ValueError("无法定位 Run 的父节点")

    插入位置 = 父节点.index(文字节点)

    新节点列表 = []

    for 文字, 是否标红 in (
            (左侧文字, False),
            (目标文字, True),
            (右侧文字, False),
    ):

        if not 文字:
            continue

        新节点 = deepcopy(文字节点)

        新文本节点 = 新节点.find(
            "w:t", NS
        )

        设置节点文字(
            新文本节点, 文字
        )

        if 是否标红:
            设置红色(新节点)

        新节点.tail = None

        新节点列表.append(新节点)

    # 保留原 Run 之后的 XML 尾部内容。
    新节点列表[-1].tail = 文字节点.tail

    父节点.remove(文字节点)

    for 偏移, 新节点 in enumerate(
            新节点列表
    ):

        父节点.insert(
            插入位置 + 偏移,
            新节点,
            )


def 标红段落文字(段落, 目标文字):
    """在段落中精确定位并标红唯一匹配的文字。"""

    if (
            not isinstance(目标文字, str)
            or not 目标文字.strip()
    ):
        raise ValueError("标红目标不能为空")

    # 先在副本中操作，避免修改失败后留下半成品。
    段落副本 = deepcopy(段落)

    原文, 映射 = 建立文字映射(
        段落副本
    )

    起点 = 原文.find(目标文字)

    if 起点 == -1:
        raise ValueError("未找到待确认文字")

    if 原文.find(目标文字, 起点 + 1) != -1:
        raise ValueError("待确认文字存在多个匹配位置")

    终点 = 起点 + len(目标文字)

    涉及节点 = [
        记录 for 记录 in 映射
        if (
                记录["起点"] < 终点
                and 记录["终点"] > 起点
        )
    ]

    if not 涉及节点:
        raise ValueError("无法定位待确认文字")

    for 记录 in reversed(涉及节点):

        局部起点 = (
                max(起点, 记录["起点"])
                - 记录["起点"]
        )

        局部终点 = (
                min(终点, 记录["终点"])
                - 记录["起点"]
        )

        拆分并标红Run(
            记录["Run节点"],
            局部起点,
            局部终点,
        )

    if 获取段落文字(段落副本) != 原文:
        raise ValueError("标红导致原文内容变化")

    验证标红结果(
        段落副本, 目标文字
    )

    # 验证成功后才写入原段落。
    段落[:] = list(段落副本)

    return {
        "标红文字": 目标文字,
        "标红字符数量": len(目标文字),
        "标红Run数量": len(涉及节点),
    }


def 验证标红结果(段落, 目标文字):
    """验证目标文字是否完整设置为红色。"""

    原文, 映射 = 建立文字映射(段落)

    起点 = 原文.find(目标文字)

    if 起点 == -1:
        raise ValueError("验证时未找到目标文字")

    if 原文.find(目标文字, 起点 + 1) != -1:
        raise ValueError("验证时目标文字不唯一")

    终点 = 起点 + len(目标文字)

    涉及节点 = [
        记录 for 记录 in 映射
        if (
                记录["起点"] < 终点
                and 记录["终点"] > 起点
        )
    ]

    for 记录 in 涉及节点:

        颜色节点 = 记录["Run节点"].find(
            "w:rPr/w:color", NS
        )

        if (
                颜色节点 is None
                or 颜色节点.get(
            属性名("val")
        ) != 标记颜色
                or 颜色节点.get(
            属性名("themeColor")
        ) is not None
        ):
            raise ValueError("目标文字未正确标红")


def 定位待确认段落(根节点, 事项):
    """根据待确认记录定位脚注及其段落。"""

    编号 = 事项.get("Word内部ID")

    if 编号 is None:
        raise ValueError("缺少 Word 内部脚注 ID")

    脚注列表 = 根节点.xpath(
        "./w:footnote[@w:id=$编号]",
        namespaces=NS,
        编号=str(编号),
    )

    if len(脚注列表) != 1:
        raise ValueError("无法唯一定位目标脚注")

    脚注 = 脚注列表[0]

    if 脚注.get(属性名("type")) is not None:
        raise ValueError("不能标记特殊脚注")

    段落序号 = 事项.get("段落序号")

    if (
            type(段落序号) is not int
            or 段落序号 < 1
    ):
        raise ValueError("缺少有效段落序号")

    段落列表 = 脚注.findall(
        ".//w:p", NS
    )

    if 段落序号 > len(段落列表):
        raise ValueError("目标段落不存在")

    return 段落列表[段落序号 - 1]


def 获取脚注内容快照(根节点):
    """记录脚注文字、编号及段落结构。"""

    return [
        {
            "ID": 脚注.get(属性名("id")),
            "类型": 脚注.get(属性名("type")),
            "段落文字": [
                获取段落文字(段落)
                for 段落 in 脚注.findall(
                    ".//w:p", NS
                )
            ],
            "脚注编号数量": len(
                脚注.findall(
                    ".//w:footnoteRef", NS
                )
            ),
        }
        for 脚注 in 根节点.findall(
            "w:footnote", NS
        )
    ]


def 标记文档待确认事项(
        输入路径,
        报告路径,
        输出路径,
):
    """读取待确认清单并生成标红后的 Word 文档。"""

    输入路径 = Path(输入路径)
    报告路径 = Path(报告路径)
    输出路径 = Path(输出路径)

    if not 输入路径.is_file():
        raise FileNotFoundError(
            f"找不到文档：{输入路径}"
        )

    if 输入路径.resolve() == 输出路径.resolve():
        raise ValueError("禁止覆盖原始文档")

    if 输出路径.exists():
        raise FileExistsError(
            f"输出文件已存在：{输出路径}"
        )

    if 输出路径.suffix.lower() != ".docx":
        raise ValueError("输出文件必须为 .docx")

    报告 = json.loads(
        报告路径.read_text(
            encoding="utf-8"
        )
    )

    if not isinstance(报告, dict):
        raise ValueError("报告格式错误")

    if 报告.get("修改后文件"):

        报告对应文件 = Path(
            报告["修改后文件"]
        )

        if (
                报告对应文件.resolve()
                != 输入路径.resolve()
        ):
            raise ValueError("报告与输入文档路径不一致")

    待确认事项 = 报告.get("待确认事项")

    if (
            not isinstance(待确认事项, list)
            or not all(
        isinstance(事项, dict)
        for 事项 in 待确认事项
    )
    ):
        raise ValueError("报告缺少有效的待确认清单")

    标记结果 = []

    输出路径.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    文件描述符, 临时文件名 = tempfile.mkstemp(
        suffix=".docx",
        dir=输出路径.parent,
    )

    os.close(文件描述符)

    临时路径 = Path(临时文件名)

    try:

        with ZipFile(输入路径, "r") as 原始文件:

            文件列表 = 原始文件.namelist()

            if "word/document.xml" not in 文件列表:
                raise ValueError("缺少 Word 正文 XML")

            if len(文件列表) != len(set(文件列表)):
                raise ValueError("压缩包存在重复文件")

            if any(
                    名称.startswith("_xmlsignatures/")
                    for 名称 in 文件列表
            ):
                raise ValueError("暂不支持数字签名文档")

            新脚注XML = None
            原始快照 = None

            if 待确认事项:

                if "word/footnotes.xml" not in 文件列表:
                    raise ValueError("文档不存在脚注")

                根节点 = 解析脚注XML(
                    原始文件.read(
                        "word/footnotes.xml"
                    )
                )

                原始快照 = 获取脚注内容快照(
                    根节点
                )

                for 事项 in 待确认事项:

                    try:

                        段落 = 定位待确认段落(
                            根节点, 事项
                        )

                        结果 = 标红段落文字(
                            段落,
                            事项.get("原文"),
                        )

                        标记结果.append({
                            **事项,
                            **结果,
                            "标记状态": "已标红",
                        })

                    except ValueError as 异常:

                        标记结果.append({
                            **事项,
                            "标记状态": "无法标红",
                            "标记失败原因": str(异常),
                        })

                if 获取脚注内容快照(
                        根节点
                ) != 原始快照:

                    raise ValueError("脚注内容发生变化")

                if any(
                        记录["标记状态"] == "已标红"
                        for 记录 in 标记结果
                ):

                    新脚注XML = etree.tostring(
                        根节点.getroottree(),
                        encoding="UTF-8",
                        xml_declaration=True,
                    )

            # 仅修改脚注 XML，其他内部文件保持不变。
            with ZipFile(临时路径, "w") as 新文件:

                新文件.comment = 原始文件.comment

                for 文件信息 in 原始文件.infolist():

                    文件名 = 文件信息.filename

                    if (
                            文件名 == "word/footnotes.xml"
                            and 新脚注XML is not None
                    ):
                        内容 = 新脚注XML

                    else:
                        内容 = 原始文件.read(文件名)

                    新文件.writestr(
                        文件信息, 内容
                    )

        # 验证输出文件的完整性及标红结果。
        with ZipFile(临时路径) as 新文件:

            if 新文件.testzip() is not None:
                raise ValueError("输出文件损坏")

            with ZipFile(输入路径) as 原始文件:

                if (
                        原始文件.namelist()
                        != 新文件.namelist()
                ):
                    raise ValueError("文档内部结构变化")

                for 文件名 in 原始文件.namelist():

                    if 文件名 == "word/footnotes.xml":
                        continue

                    if (
                            原始文件.read(文件名)
                            != 新文件.read(文件名)
                    ):
                        raise ValueError(
                            f"非目标文件被修改：{文件名}"
                        )

            if 新脚注XML is not None:

                验证根节点 = 解析脚注XML(
                    新文件.read(
                        "word/footnotes.xml"
                    )
                )

                if (
                        获取脚注内容快照(验证根节点)
                        != 原始快照
                ):
                    raise ValueError("输出脚注内容验证失败")

                for 记录 in 标记结果:

                    if 记录["标记状态"] != "已标红":
                        continue

                    段落 = 定位待确认段落(
                        验证根节点, 记录
                    )

                    验证标红结果(
                        段落,
                        记录["标红文字"],
                    )

        # 验证通过后生成正式文件。
        os.link(临时路径, 输出路径)

        已标红数量 = sum(
            记录["标记状态"] == "已标红"
            for 记录 in 标记结果
        )

        return {
            "原始文件": str(输入路径),
            "修改后文件": str(输出路径),
            "待确认总数": len(待确认事项),
            "已标红数量": 已标红数量,
            "无法标红数量": (
                    len(待确认事项) - 已标红数量
            ),
            "待确认事项": 标记结果,
        }

    finally:

        临时路径.unlink(missing_ok=True)


if __name__ == "__main__":

    报告 = 标记文档待确认事项(
        "output/citation_normalized.docx",
        "output/citation_replacement_report.json",
        "output/citation_marked.docx",
    )

    报告路径 = Path(
        "output/uncertainty_report.json"
    )

    报告路径.write_text(
        json.dumps(
            报告,
            ensure_ascii=False,
            indent=4,
        ),
        encoding="utf-8",
    )

    print(json.dumps(
        报告,
        ensure_ascii=False,
        indent=4,
    ))

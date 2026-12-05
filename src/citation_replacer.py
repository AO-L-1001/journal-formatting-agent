
import json
import os
import tempfile

from copy import deepcopy
from difflib import SequenceMatcher
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from src.footnote_analyzer import NS, 属性名
from src.footnote_formatter import 解析脚注XML
from src.citation_normalizer import (
    加载引注规则,
    规范化引注,
)


XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def 获取段落文字(段落):
    """获取段落中的全部普通文字。"""

    return "".join(
        节点.text or ""
        for 节点 in 段落.findall(".//w:t", NS)
    )


def 获取格式签名(文字节点):
    """获取文字片段的格式，用于判断格式是否一致。"""

    属性 = 文字节点.find("w:rPr", NS)

    if 属性 is None:
        return b""

    return etree.tostring(
        属性,
        method="c14n",
        exclusive=True,
    )


def 建立文字映射(段落):
    """建立段落文字与 Word XML 节点之间的对应关系。"""

    映射 = []
    文字列表 = []
    位置 = 0
    已出现正文 = False


    # 允许跳过不包含可见文字的编辑位置书签。
    安全书签ID = set()

    子节点列表 = list(段落)

    for 索引, 节点 in enumerate(子节点列表):

        if (
                节点.tag == 属性名("bookmarkStart")
                and 节点.get(属性名("name")) == "_GoBack"
                and 索引 + 1 < len(子节点列表)
        ):

            后续节点 = 子节点列表[索引 + 1]

            书签ID = 节点.get(属性名("id"))

            if (
                    书签ID is not None
                    and 后续节点.tag == 属性名("bookmarkEnd")
                    and 后续节点.get(属性名("id")) == 书签ID
            ):
                安全书签ID.add(书签ID)

    for 节点 in 段落:

        if 节点.tag == 属性名("pPr"):
            continue

        if (
                节点.tag in (
                属性名("bookmarkStart"),
                属性名("bookmarkEnd"),
        )
                and 节点.get(属性名("id")) in 安全书签ID
        ):
            continue

        if 节点.tag != 属性名("r"):
            raise ValueError(
                "段落包含暂不支持的复杂结构："
                f"{etree.QName(节点).localname}"
            )


        文字节点列表 = 节点.findall("w:t", NS)

        其他节点 = [
            子节点 for 子节点 in 节点
            if 子节点.tag not in (
                属性名("rPr"),
                属性名("t"),
            )
        ]

        # 保留位于文字之前的脚注编号及制表符。
        if 其他节点:

            允许标签 = {
                属性名("footnoteRef"),
                属性名("tab"),
            }

            if (
                    not 已出现正文
                    and not 文字节点列表
                    and all(
                子节点.tag in 允许标签
                for 子节点 in 其他节点
            )
            ):
                continue

            raise ValueError(
                "文字包含域代码、特殊符号或复杂结构"
            )

        if len(文字节点列表) > 1:
            raise ValueError(
                "暂不支持单个 Run 中的多个文字节点"
            )

        if not 文字节点列表:
            continue

        文字节点 = 文字节点列表[0]
        文字 = 文字节点.text or ""

        if not 文字:
            continue

        已出现正文 = True

        映射.append({
            "起点": 位置,
            "终点": 位置 + len(文字),
            "节点": 文字节点,
            "Run节点": 节点,
            "格式签名": 获取格式签名(节点),
        })

        文字列表.append(文字)
        位置 += len(文字)

    return "".join(文字列表), 映射


def 设置节点文字(节点, 文字):
    """写入文字，并保留首尾空格。"""

    节点.text = 文字

    if 文字 and (
            文字[0].isspace()
            or 文字[-1].isspace()
    ):
        节点.set(XML_SPACE, "preserve")


def 安全替换段落文字(段落, 原始文本, 新文本):
    """仅替换文字差异，并尽量保留原有格式。"""

    if 原始文本 == 新文本:
        return {
            "是否修改": False,
            "修改片段数量": 0,
        }

    if not 原始文本:
        raise ValueError("暂不支持向空段落插入文字")

    if not isinstance(新文本, str):
        raise TypeError("新文本必须为字符串")

    if any(字符 in 新文本 for 字符 in "\r\n\t"):
        raise ValueError("暂不支持修改段落或制表符结构")

    # 在副本中操作，任何一步失败都不会破坏原段落。
    段落副本 = deepcopy(段落)

    当前文本, 映射 = 建立文字映射(段落副本)

    if 当前文本 != 原始文本:
        raise ValueError("原始文本与 Word 实际内容不一致")

    比较器 = SequenceMatcher(
        None,
        原始文本,
        新文本,
        autojunk=False,
    )

    修改操作 = [
        操作
        for 操作 in 比较器.get_opcodes()
        if 操作[0] != "equal"
    ]

    # 从后向前执行，避免较早位置的偏移发生变化。
    for 类型, 起点, 终点, 新起点, 新终点 in reversed(
            修改操作
    ):

        替换文字 = 新文本[新起点:新终点]

        if 类型 == "insert":

            左侧 = [
                记录 for 记录 in 映射
                if 记录["起点"] < 起点 <= 记录["终点"]
            ]

            右侧 = [
                记录 for 记录 in 映射
                if 记录["起点"] <= 起点 < 记录["终点"]
            ]

            候选 = 左侧 + 右侧

            if not 候选:
                raise ValueError("无法定位插入位置")

            if len({
                记录["格式签名"]
                for 记录 in 候选
            }) > 1:
                raise ValueError("插入位置存在不同文字格式")

            目标 = 候选[0]
            节点 = 目标["节点"]

            偏移 = 起点 - 目标["起点"]
            原文 = 节点.text or ""

            设置节点文字(
                节点,
                原文[:偏移]
                + 替换文字
                + 原文[偏移:],
                )

            continue

        涉及节点 = [
            记录 for 记录 in 映射
            if (
                    记录["起点"] < 终点
                    and 记录["终点"] > 起点
            )
        ]

        if not 涉及节点:
            raise ValueError("无法定位替换目标")

        # 跨越不同格式时，不擅自决定新文字的格式。
        if len({
            记录["格式签名"]
            for 记录 in 涉及节点
        }) > 1:
            raise ValueError("替换范围包含不同文字格式")

        for 索引, 记录 in enumerate(涉及节点):

            节点 = 记录["节点"]
            原文 = 节点.text or ""

            局部起点 = (
                    max(起点, 记录["起点"])
                    - 记录["起点"]
            )

            局部终点 = (
                    min(终点, 记录["终点"])
                    - 记录["起点"]
            )

            插入内容 = (
                替换文字 if 索引 == 0 else ""
            )

            设置节点文字(
                节点,
                原文[:局部起点]
                + 插入内容
                + 原文[局部终点:],
                )

    if 获取段落文字(段落副本) != 新文本:
        raise ValueError("替换结果与目标文本不一致")

    # 验证成功后，才将副本内容写入原段落。
    段落[:] = list(段落副本)

    return {
        "是否修改": True,
        "修改片段数量": len(修改操作),
    }


def 规范化文档脚注(输入路径, 规则路径, 输出路径):
    """规范化 Word 脚注文本并另存为新的文档。"""

    输入路径 = Path(输入路径)
    输出路径 = Path(输出路径)

    if not 输入路径.is_file():
        raise FileNotFoundError(
            f"找不到文件：{输入路径}"
        )

    if 输入路径.resolve() == 输出路径.resolve():
        raise ValueError("禁止覆盖原始论文")

    if 输出路径.exists():
        raise FileExistsError(
            f"输出文件已存在：{输出路径}"
        )

    if 输出路径.suffix.lower() != ".docx":
        raise ValueError("输出文件必须为 .docx")

    规则 = 加载引注规则(规则路径)

    修改记录 = []
    待确认事项 = []

    脚注数量 = 0
    新脚注XML = None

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

            if "word/footnotes.xml" in 文件列表:

                根节点 = 解析脚注XML(
                    原始文件.read("word/footnotes.xml")
                )

                正文 = 解析脚注XML(
                    原始文件.read("word/document.xml")
                )

                引用编号 = list(dict.fromkeys(
                    节点.get(属性名("id"))
                    for 节点 in 正文.findall(
                        ".//w:footnoteReference", NS
                    )
                ))

                脚注表 = {}

                for 脚注 in 根节点.findall(
                        "w:footnote", NS
                ):

                    if 脚注.get(属性名("type")) is not None:
                        continue

                    编号 = 脚注.get(属性名("id"))

                    if 编号 in 脚注表:
                        raise ValueError("存在重复脚注 ID")

                    脚注表[编号] = 脚注

                脚注数量 = sum(
                    编号 in 脚注表
                    for 编号 in 引用编号
                )

                for 脚注序号, 编号 in enumerate(
                        引用编号, start=1
                ):

                    if 编号 not in 脚注表:
                        待确认事项.append({
                            "脚注序号": 脚注序号,
                            "Word内部ID": 编号,
                            "原因": "正文引用的脚注不存在",
                        })
                        continue

                    脚注 = 脚注表[编号]

                    for 段落序号, 段落 in enumerate(
                            脚注.findall(".//w:p", NS),
                            start=1,
                    ):

                        原文 = 获取段落文字(段落)

                        位置 = {
                            "脚注序号": 脚注序号,
                            "Word内部ID": 编号,
                            "段落序号": 段落序号,
                        }

                        结果 = 规范化引注(
                            原文, 规则
                        )

                        for 事项 in 结果["待确认事项"]:

                            待确认事项.append({
                                **位置,
                                **事项,
                            })

                        if not 结果["是否修改"]:
                            continue

                        # 存在异常信息时，暂不修改整个段落。
                        if 结果["待确认事项"]:
                            continue

                        新文本 = 结果["规范化文本"]

                        try:

                            安全替换段落文字(
                                段落,
                                原文,
                                新文本,
                            )

                        except ValueError as 异常:

                            待确认事项.append({
                                **位置,
                                "原文": 原文,
                                "建议文本": 新文本,
                                "原因": str(异常),
                            })

                            continue

                        修改记录.append({
                            **位置,
                            "修改前": 原文,
                            "修改后": 新文本,
                            "具体修改": 结果["修改记录"],
                        })

                if 修改记录:

                    新脚注XML = etree.tostring(
                        根节点.getroottree(),
                        encoding="UTF-8",
                        xml_declaration=True,
                    )

            # 只替换脚注 XML，不修改正文及其他文件。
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

        # 验证生成的压缩包和目标文字。
        with ZipFile(临时路径, "r") as 新文件:

            if 新文件.testzip() is not None:
                raise ValueError("生成的 Word 文件损坏")

            with ZipFile(输入路径, "r") as 原始文件:

                if (
                        新文件.namelist()
                        != 原始文件.namelist()
                ):
                    raise ValueError("文档内部文件发生变化")

                for 文件名 in 原始文件.namelist():

                    if 文件名 == "word/footnotes.xml":
                        continue

                    if (
                            新文件.read(文件名)
                            != 原始文件.read(文件名)
                    ):
                        raise ValueError(
                            f"非目标文件发生变化：{文件名}"
                        )

            if 新脚注XML is not None:

                验证根节点 = 解析脚注XML(
                    新文件.read("word/footnotes.xml")
                )

                for 记录 in 修改记录:

                    目标脚注 = 验证根节点.xpath(
                        "./w:footnote[@w:id=$编号]",
                        namespaces=NS,
                        编号=记录["Word内部ID"],
                    )[0]

                    目标段落 = 目标脚注.findall(
                        ".//w:p", NS
                    )[记录["段落序号"] - 1]

                    if (
                            获取段落文字(目标段落)
                            != 记录["修改后"]
                    ):
                        raise ValueError("保存后的文字验证失败")

        # 验证通过后发布文件，不覆盖已有输出。
        os.link(临时路径, 输出路径)

        return {
            "原始文件": str(输入路径),
            "修改后文件": str(输出路径),
            "脚注数量": 脚注数量,
            "修改段落数量": len(修改记录),
            "待确认数量": len(待确认事项),
            "修改记录": 修改记录,
            "待确认事项": 待确认事项,
        }

    finally:

        临时路径.unlink(missing_ok=True)


if __name__ == "__main__":

    报告 = 规范化文档脚注(
        "examples/footnote_test.docx",
        "rules/citation_demo.json",
        "output/citation_normalized.docx",
    )

    报告路径 = Path(
        "output/citation_replacement_report.json"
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

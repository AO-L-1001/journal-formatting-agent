
import json
import os
import tempfile

from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from src.footnote_analyzer import W, NS, 属性名
from src.rule_engine import 检查文档


def 获取或创建节点(父节点, 标签):
    """获取指定子节点，不存在时创建。"""

    节点 = 父节点.find(f"w:{标签}", NS)

    if 节点 is None:
        节点 = etree.Element(属性名(标签))
        插入位置 = 0

        if 标签 == "rFonts":
            字符样式 = 父节点.find("w:rStyle", NS)

            if 字符样式 is not None:
                插入位置 = 父节点.index(字符样式) + 1

        父节点.insert(插入位置, 节点)

    return 节点


def 定位文字节点(脚注根节点, 记录):
    """根据检查报告定位对应的脚注文字节点。"""

    脚注 = 脚注根节点.xpath(
        "./w:footnote[@w:id=$编号]",
        namespaces=NS,
        编号=str(记录["Word内部ID"]),
    )

    if len(脚注) != 1:
        raise ValueError("无法唯一定位目标脚注")

    段落列表 = 脚注[0].findall(".//w:p", NS)

    段落索引 = 记录["段落序号"] - 1

    if not 0 <= 段落索引 < len(段落列表):
        raise ValueError("无法定位目标段落")

    段落 = 段落列表[段落索引]

    文字节点列表 = []

    for 节点 in 段落.findall(".//w:r", NS):

        文字 = "".join(
            子节点.text or ""
            for 子节点 in 节点.findall("w:t", NS)
        )

        if 文字:
            文字节点列表.append((节点, 文字))

    片段索引 = 记录["文字片段序号"] - 1

    if not 0 <= 片段索引 < len(文字节点列表):
        raise ValueError("无法定位目标文字片段")

    节点, 文字 = 文字节点列表[片段索引]

    if 文字 != 记录["文字"]:
        raise ValueError("目标文字与检查报告不一致")

    return 节点


def 修改文字格式(文字节点, 属性, 要求值):
    """修改单个文字片段的指定格式。"""

    if 属性 not in (
            "中文字体",
            "西文字体",
            "字号_pt",
    ):
        raise ValueError(f"暂不支持修改：{属性}")

    if 要求值 is None:
        raise ValueError("修改目标值不能为空")

    if 属性 == "字号_pt":

        半磅字号 = 要求值 * 2

        if not float(半磅字号).is_integer():
            raise ValueError(
                "Word 字号必须为 0.5pt 的整数倍"
            )

    文字属性 = 获取或创建节点(
        文字节点, "rPr"
    )

    if 属性 == "中文字体":

        字体节点 = 获取或创建节点(
            文字属性, "rFonts"
        )

        字体节点.set(
            属性名("eastAsia"), 要求值
        )

        字体节点.attrib.pop(
            属性名("eastAsiaTheme"), None
        )

    elif 属性 == "西文字体":

        字体节点 = 获取或创建节点(
            文字属性, "rFonts"
        )

        for 字段 in ("ascii", "hAnsi"):

            字体节点.set(
                属性名(字段), 要求值
            )

            字体节点.attrib.pop(
                属性名(字段 + "Theme"), None
            )

    elif 属性 == "字号_pt":

        字号节点 = 文字属性.find("w:sz", NS)

        if 字号节点 is None:

            字号节点 = etree.Element(
                属性名("sz")
            )

            后续标签 = {
                属性名(标签)
                for 标签 in (
                    "szCs", "highlight", "u",
                    "effect", "bdr", "shd",
                    "fitText", "vertAlign", "rtl",
                    "cs", "em", "lang", "eastAsianLayout",
                    "specVanish", "oMath", "rPrChange",
                )
            }

            for 索引, 子节点 in enumerate(文字属性):

                if 子节点.tag in 后续标签:
                    文字属性.insert(索引, 字号节点)
                    break

            else:
                文字属性.append(字号节点)

        字号节点.set(
            属性名("val"),
            str(int(半磅字号)),
        )


def 解析脚注XML(XML内容):
    """解析 XML，尽量保留原始文档结构。"""

    解析器 = etree.XMLParser(
        remove_blank_text=False,
        resolve_entities=False,
        no_network=True,
    )

    根节点 = etree.fromstring(
        XML内容, parser=解析器
    )

    if 根节点.getroottree().docinfo.doctype:
        raise ValueError("不支持包含 DTD 的脚注 XML")

    return 根节点


def 获取文字快照(根节点):
    """记录脚注文字内容，用于验证修改前后的一致性。"""

    return [
        (
            节点.get(属性名("id")),
            tuple(
                文字.text
                for 文字 in 节点.findall(".//w:t", NS)
            ),
        )
        for 节点 in 根节点.findall("w:footnote", NS)
    ]


def 检查项目标识(记录):
    """生成可用于前后报告比对的检查项目标识。"""

    return (
        记录["脚注序号"],
        记录["Word内部ID"],
        记录["段落序号"],
        记录["文字片段序号"],
        记录["检查项目"],
    )


def 修改脚注格式(输入路径, 规则路径, 输出路径):
    """检查、修改并验证 Word 脚注格式。"""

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

    修改前报告 = 检查文档(
        输入路径, 规则路径
    )

    待修改项目 = 修改前报告["不符合项目"]

    修改记录 = []

    输出路径.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # 先生成临时文件，验证通过后再发布最终文件。
    文件描述符, 临时文件名 = tempfile.mkstemp(
        suffix=".docx",
        dir=输出路径.parent,
    )

    os.close(文件描述符)

    临时路径 = Path(临时文件名)

    try:

        with ZipFile(输入路径, "r") as 原始文件:

            文件列表 = 原始文件.namelist()

            if len(文件列表) != len(set(文件列表)):
                raise ValueError("Word 压缩包存在重复文件")

            if any(
                    名称.startswith("_xmlsignatures/")
                    for 名称 in 文件列表
            ):
                raise ValueError("暂不支持修改数字签名文档")

            新脚注XML = None

            if 待修改项目:

                根节点 = 解析脚注XML(
                    原始文件.read("word/footnotes.xml")
                )

                原始文字 = 获取文字快照(根节点)

                for 记录 in 待修改项目:

                    文字节点 = 定位文字节点(
                        根节点, 记录
                    )

                    修改文字格式(
                        文字节点,
                        记录["检查项目"],
                        记录["要求值"],
                    )

                    修改记录.append({
                        **记录,
                        "执行状态": "已执行",
                    })

                if 获取文字快照(根节点) != 原始文字:
                    raise ValueError("脚注文字内容发生变化")

                新脚注XML = etree.tostring(
                    根节点.getroottree(),
                    encoding="UTF-8",
                    xml_declaration=True,
                )

            # 仅替换脚注 XML，其余内部文件保持内容不变。
            with ZipFile(临时路径, "w") as 新文件:

                新文件.comment = 原始文件.comment

                for 文件信息 in 原始文件.infolist():

                    if (
                            文件信息.filename
                            == "word/footnotes.xml"
                            and 新脚注XML is not None
                    ):
                        内容 = 新脚注XML

                    else:
                        内容 = 原始文件.read(
                            文件信息.filename
                        )

                    新文件.writestr(
                        文件信息, 内容
                    )

        修改后报告 = 检查文档(
            临时路径, 规则路径
        )

        修改后状态表 = {
            检查项目标识(记录): 记录["检查状态"]
            for 记录 in 修改后报告["全部检查结果"]
        }

        修改前状态表 = {
            检查项目标识(记录): 记录["检查状态"]
            for 记录 in 修改前报告["全部检查结果"]
        }

        for 记录 in 修改记录:

            标识 = 检查项目标识(记录)

            记录["验证状态"] = 修改后状态表.get(
                标识, "无法判断"
            )

            if 记录["验证状态"] != "符合":
                raise ValueError(
                    "格式修改未通过验证："
                    f"{记录['文字']}"
                )

        if 修改前状态表.keys() != 修改后状态表.keys():
            raise ValueError("修改前后检查项目不一致")

        for 标识, 状态 in 修改前状态表.items():

            if (
                    状态 == "符合"
                    and 修改后状态表[标识] != "符合"
            ):
                raise ValueError("修改导致原有合规项目出现问题")

        # 不覆盖已存在的输出文件。
        os.link(临时路径, 输出路径)

        修改后报告["文档名称"] = 输出路径.name

        return {
            "原始文件": str(输入路径),
            "修改后文件": str(输出路径),
            "修改项目数量": len(修改记录),
            "修改前统计": 修改前报告["检查统计"],
            "修改后统计": 修改后报告["检查统计"],
            "修改记录": 修改记录,
            "修改后检查报告": 修改后报告,
        }

    finally:

        临时路径.unlink(missing_ok=True)


if __name__ == "__main__":

    报告 = 修改脚注格式(
        "examples/footnote_test.docx",
        "rules/footnote_demo.json",
        "output/footnote_formatted.docx",
    )

    报告路径 = Path(
        "output/footnote_formatting_report.json"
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
        {
            "修改项目数量": 报告["修改项目数量"],
            "修改前统计": 报告["修改前统计"],
            "修改后统计": 报告["修改后统计"],
        },
        ensure_ascii=False,
        indent=4,
    ))

    print(f"修改报告已生成：{报告路径}")

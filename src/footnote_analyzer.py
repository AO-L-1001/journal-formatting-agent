
from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET
from src.read_footnote_format import 读取文字直接格式

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"

NS = {"w": W, "a": A}


def 属性名(名称):
    """生成 Word XML 属性的完整名称。"""
    return f"{{{W}}}{名称}"

def 合并字体设置(基础设置, 覆盖设置):
    """逐层合并字体设置，处理显式字体与主题字体的覆盖关系。"""

    结果 = dict(基础设置)

    for 显式字段, 主题字段 in (
            ("ascii", "asciiTheme"),
            ("hAnsi", "hAnsiTheme"),
            ("eastAsia", "eastAsiaTheme"),
            ("cs", "cstheme"),
    ):
        if 主题字段 in 覆盖设置:
            结果.pop(显式字段, None)

        elif 显式字段 in 覆盖设置:
            结果.pop(主题字段, None)

    结果.update(覆盖设置)

    return 结果


def 合并文字格式(基础格式, 覆盖格式):
    """使用较高层级的有效设置覆盖基础文字格式。"""

    结果 = {
        "字体设置": 合并字体设置(
            基础格式.get("字体设置", {}),
            覆盖格式.get("字体设置", {}),
        ),
        "字号_pt": 基础格式.get("字号_pt"),
    }

    if 覆盖格式.get("字号_pt") is not None:
        结果["字号_pt"] = 覆盖格式["字号_pt"]

    return 结果


def 读取文档默认格式(压缩包):
    """读取 styles.xml 中定义的文档默认文字格式。"""

    结果 = {
        "字体设置": {},
        "字号_pt": None,
    }

    if "word/styles.xml" not in 压缩包.namelist():
        return 结果

    根节点 = ET.fromstring(
        压缩包.read("word/styles.xml")
    )

    默认属性 = 根节点.find(
        "w:docDefaults/w:rPrDefault/w:rPr", NS
    )

    if 默认属性 is None:
        return 结果

    临时文字节点 = ET.Element(属性名("r"))
    临时文字节点.append(默认属性)

    默认格式 = 读取文字直接格式(临时文字节点)

    return 合并文字格式(结果, 默认格式)


def 查找默认段落样式(样式表):
    """查找文档声明的默认段落样式。"""

    for 样式ID, 样式 in 样式表.items():

        if (
                样式.get(属性名("type")) == "paragraph"
                and 样式.get(属性名("default"))
                in ("1", "true", "on")
        ):
            return 样式ID

    return None


def 读取主题字体(压缩包):
    """读取文档主题中的主要和次要字体。"""
    结果 = {"major": {}, "minor": {}}
    路径 = "word/theme/theme1.xml"

    if 路径 not in 压缩包.namelist():
        return 结果

    根节点 = ET.fromstring(压缩包.read(路径))

    for 类型 in ("major", "minor"):
        节点 = 根节点.find(f".//a:{类型}Font", NS)

        if 节点 is None:
            continue

        拉丁字体 = 节点.find("a:latin", NS)
        东亚字体 = 节点.find("a:ea", NS)

        if 拉丁字体 is not None:
            结果[类型]["西文"] = 拉丁字体.get("typeface")

        if 东亚字体 is not None:
            结果[类型]["东亚"] = 东亚字体.get("typeface")

        for 字体 in 节点.findall("a:font", NS):
            语言 = 字体.get("script")

            if 语言 in ("Hans", "Hant"):
                结果[类型][语言] = 字体.get("typeface")

    return 结果


def 读取样式(压缩包):
    """建立 Word 样式 ID 与样式定义的对应关系。"""
    路径 = "word/styles.xml"

    if 路径 not in 压缩包.namelist():
        return {}

    根节点 = ET.fromstring(压缩包.read(路径))

    return {
        样式.get(属性名("styleId")): 样式
        for 样式 in 根节点.findall("w:style", NS)
    }


def 读取样式属性(样式):
    """读取单个样式直接定义的字体、字号和父样式。"""
    结果 = {
        "名称": None,
        "父样式": None,
        "字体设置": {},
        "字号_pt": None,
    }

    名称 = 样式.find("w:name", NS)
    父样式 = 样式.find("w:basedOn", NS)
    文字格式 = 样式.find("w:rPr", NS)

    if 名称 is not None:
        结果["名称"] = 名称.get(属性名("val"))

    if 父样式 is not None:
        结果["父样式"] = 父样式.get(属性名("val"))

    if 文字格式 is not None:
        字体 = 文字格式.find("w:rFonts", NS)
        字号 = 文字格式.find("w:sz", NS)

        if 字体 is not None:
            for 字段 in (
                    "ascii", "hAnsi", "eastAsia",
                    "asciiTheme", "hAnsiTheme", "eastAsiaTheme"
            ):
                值 = 字体.get(属性名(字段))

                if 值 is not None:
                    结果["字体设置"][字段] = 值

        if 字号 is not None:
            值 = 字号.get(属性名("val"))

            if 值 is not None:
                结果["字号_pt"] = int(值) / 2

    return 结果


def 合并继承样式(样式ID, 样式表):
    """从父样式到子样式逐层合并文字格式。"""
    样式链 = []
    已访问 = set()
    当前ID = 样式ID

    while 当前ID and 当前ID not in 已访问:
        已访问.add(当前ID)
        样式 = 样式表.get(当前ID)

        if 样式 is None:
            break

        信息 = 读取样式属性(样式)
        样式链.append((当前ID, 信息))
        当前ID = 信息["父样式"]

    字体设置 = {}
    字号 = None

    for _, 信息 in reversed(样式链):
        字体设置 = 合并字体设置(
            字体设置,
            信息["字体设置"],
        )

        if 信息["字号_pt"] is not None:
            字号 = 信息["字号_pt"]

    return {
        "样式链": [
            {"ID": 编号, "名称": 信息["名称"]}
            for 编号, 信息 in 样式链
        ],
        "字体设置": 字体设置,
        "字号_pt": 字号,
    }



def 解析字体(字体设置, 主题字体):
    """将显式字体和主题字体设置解析为中西文字体。"""

    def 主题查找(名称, 语言):
        if not 名称:
            return None

        if 名称.startswith("major"):
            类型 = "major"

        elif 名称.startswith("minor"):
            类型 = "minor"

        else:
            return None

        字体表 = 主题字体.get(类型, {})

        if 语言 == "中文":
            return (
                    字体表.get("东亚")
                    or 字体表.get("Hans")
            )

        return 字体表.get("西文")

    def 解析单类字体(显式字段, 主题字段, 语言):

        if 主题字段 in 字体设置:
            return 主题查找(
                字体设置[主题字段], 语言
            )

        return 字体设置.get(显式字段)

    中文 = 解析单类字体(
        "eastAsia", "eastAsiaTheme", "中文"
    )

    if (
            "ascii" in 字体设置
            or "asciiTheme" in 字体设置
    ):
        西文 = 解析单类字体(
            "ascii", "asciiTheme", "西文"
        )

    else:
        西文 = 解析单类字体(
            "hAnsi", "hAnsiTheme", "西文"
        )

    return {
        "中文": 中文,
        "西文": 西文,
    }


def 分析文字片段(
        文字节点,
        段落格式,
        样式表,
        主题字体,
):
    """综合分析单个 Run 的继承格式和直接格式。"""

    直接格式 = 读取文字直接格式(文字节点)

    字符样式ID = 直接格式["字符样式ID"]

    字符样式 = 合并继承样式(
        字符样式ID, 样式表
    )

    生效格式 = 合并文字格式(
        段落格式, 字符样式
    )

    生效格式 = 合并文字格式(
        生效格式, 直接格式
    )

    字体 = 解析字体(
        生效格式["字体设置"],
        主题字体,
    )

    return {
        "文字": 直接格式["文字"],
        "字符样式ID": 字符样式ID,
        "字符样式继承链": 字符样式["样式链"],
        "直接格式": 直接格式,
        "中文字体": 字体["中文"],
        "西文字体": 字体["西文"],
        "字号_pt": 生效格式["字号_pt"],
    }



def 分析脚注(文件路径):
    """按照正文引用顺序分析脚注及各文字片段的格式。"""

    路径 = Path(文件路径)

    if not 路径.is_file():
        raise FileNotFoundError(f"找不到文件：{路径}")

    with ZipFile(路径, "r") as 压缩包:

        文件列表 = set(压缩包.namelist())

        if "word/document.xml" not in 文件列表:
            raise ValueError("文件缺少 Word 正文 XML")

        if "word/footnotes.xml" not in 文件列表:
            return []

        主题字体 = 读取主题字体(压缩包)
        样式表 = 读取样式(压缩包)

        文档默认格式 = 读取文档默认格式(压缩包)

        默认段落样式ID = 查找默认段落样式(
            样式表
        )

        正文 = ET.fromstring(
            压缩包.read("word/document.xml")
        )

        引用编号 = [
            节点.get(属性名("id"))
            for 节点 in 正文.findall(
                ".//w:footnoteReference", NS
            )
        ]

        脚注根节点 = ET.fromstring(
            压缩包.read("word/footnotes.xml")
        )

        脚注记录 = {}

        for 脚注 in 脚注根节点.findall(
                "w:footnote", NS
        ):

            if 脚注.get(属性名("type")) is not None:
                continue

            编号 = 脚注.get(属性名("id"))

            段落记录 = []
            段落文字 = []
            全部文字片段 = []

            for 段落 in 脚注.findall(".//w:p", NS):

                样式节点 = 段落.find(
                    "w:pPr/w:pStyle", NS
                )

                样式ID = 默认段落样式ID

                if 样式节点 is not None:
                    样式ID = 样式节点.get(
                        属性名("val")
                    )

                样式信息 = 合并继承样式(
                    样式ID, 样式表
                )

                段落格式 = 合并文字格式(
                    文档默认格式, 样式信息
                )

                段落字体 = 解析字体(
                    段落格式["字体设置"],
                    主题字体,
                )

                文字片段 = []

                for 文字节点 in 段落.findall(
                        ".//w:r", NS
                ):

                    片段 = 分析文字片段(
                        文字节点,
                        段落格式,
                        样式表,
                        主题字体,
                    )

                    if 片段["文字"]:
                        文字片段.append(片段)

                文字 = "".join(
                    片段["文字"]
                    for 片段 in 文字片段
                )

                if 文字.strip():
                    段落文字.append(文字)

                段落记录.append({
                    "段落序号": len(段落记录) + 1,
                    "段落样式ID": 样式ID,
                    "样式继承链": 样式信息["样式链"],
                    "中文字体": 段落字体["中文"],
                    "西文字体": 段落字体["西文"],
                    "字号_pt": 段落格式["字号_pt"],
                    "文字片段": 文字片段,
                })

                全部文字片段.extend(文字片段)

            有效文字片段 = [
                片段
                for 片段 in 全部文字片段
                if 片段["文字"].strip()
            ]

            def 汇总属性(属性):
                值列表 = [
                    片段[属性]
                    for 片段 in 有效文字片段
                ]

                不同值 = list(dict.fromkeys(值列表))

                if not 不同值:
                    return None

                if len(不同值) == 1:
                    return 不同值[0]

                return "混合"

            格式组合 = {
                (
                    片段["中文字体"],
                    片段["西文字体"],
                    片段["字号_pt"],
                )
                for 片段 in 有效文字片段
            }

            首段 = 段落记录[0] if 段落记录 else {}

            脚注记录[编号] = {
                "Word内部ID": 编号,
                "脚注内容": "\n".join(段落文字),
                "段落样式ID": 首段.get("段落样式ID"),
                "样式继承链": 首段.get(
                    "样式继承链", []
                ),
                "中文字体": 汇总属性("中文字体"),
                "西文字体": 汇总属性("西文字体"),
                "字号_pt": 汇总属性("字号_pt"),
                "存在混合格式": len(格式组合) > 1,
                "段落数量": len(段落记录),
                "文字片段数量": len(全部文字片段),
                "段落": 段落记录,
                "检测说明": (
                    "基于文档默认格式、段落样式、"
                    "字符样式及文字级直接格式推断"
                ),
            }

    结果 = []

    for 编号 in 引用编号:

        if 编号 not in 脚注记录:
            continue

        结果.append({
            "脚注序号": len(结果) + 1,
            **脚注记录[编号],
        })

    return 结果


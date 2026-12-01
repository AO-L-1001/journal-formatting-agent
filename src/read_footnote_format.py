
from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def 属性名(名称):
    """生成 Word XML 属性的完整名称。"""
    return f"{{{W}}}{名称}"


def 读取文字直接格式(文字节点):
    """读取单个 Run 中直接设置的文字格式。"""

    结果 = {
        "文字": "".join(
            节点.text or ""
            for 节点 in 文字节点.findall("w:t", NS)
        ),
        "字体设置": {},
        "字号_pt": None,
        "加粗": None,
        "斜体": None,
        "字符样式ID": None,
    }

    文字属性 = 文字节点.find("w:rPr", NS)

    if 文字属性 is None:
        return 结果

    字体 = 文字属性.find("w:rFonts", NS)

    if 字体 is not None:
        for 字段 in (
                "ascii", "hAnsi", "eastAsia",
                "asciiTheme", "hAnsiTheme", "eastAsiaTheme",
                "cs", "cstheme"
        ):
            值 = 字体.get(属性名(字段))

            if 值 is not None:
                结果["字体设置"][字段] = 值

    字号 = 文字属性.find("w:sz", NS)

    if 字号 is not None:
        值 = 字号.get(属性名("val"))

        if 值 is not None:
            结果["字号_pt"] = int(值) / 2

    for 标签, 名称 in (
            ("b", "加粗"),
            ("i", "斜体")
    ):
        节点 = 文字属性.find(f"w:{标签}", NS)

        if 节点 is not None:
            值 = 节点.get(属性名("val"))
            结果[名称] = 值 not in ("0", "false", "off")

    字符样式 = 文字属性.find("w:rStyle", NS)

    if 字符样式 is not None:
        结果["字符样式ID"] = 字符样式.get(属性名("val"))

    return 结果


def read_footnote_format(file_path):
    """读取文档所有普通脚注的文字级直接格式。"""

    路径 = Path(file_path)

    if not 路径.is_file():
        raise FileNotFoundError(f"找不到文件：{路径}")

    结果 = []

    with ZipFile(路径, "r") as 压缩包:

        if "word/footnotes.xml" not in 压缩包.namelist():
            return 结果

        根节点 = ET.fromstring(
            压缩包.read("word/footnotes.xml")
        )

        for 脚注 in 根节点.findall("w:footnote", NS):

            if 脚注.get(属性名("type")) is not None:
                continue

            文字片段 = []

            for 文字节点 in 脚注.findall(".//w:r", NS):

                格式 = 读取文字直接格式(文字节点)

                if 格式["文字"].strip():
                    文字片段.append(格式)

            结果.append({
                "Word内部ID": 脚注.get(属性名("id")),
                "文字片段": 文字片段,
            })

    return 结果


if __name__ == "__main__":
    import json

    结果 = read_footnote_format(
        "examples/footnote_test.docx"
    )

    print(json.dumps(
        结果,
        ensure_ascii=False,
        indent=4
    ))


import pytest

from zipfile import ZipFile
from lxml import etree

from src.footnote_analyzer import W, NS

from src.citation_replacer import (
    获取段落文字,
    安全替换段落文字,
    规范化文档脚注,
)


def test_单个文字片段替换():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:t>宋文《xxx》，pp25-30</w:t>
            </w:r>
        </w:p>
    """)

    结果 = 安全替换段落文字(
        段落,
        "宋文《xxx》，pp25-30",
        "宋文《xxx》，25页-30页",
    )

    assert 结果["是否修改"] is True

    assert 获取段落文字(段落) == (
        "宋文《xxx》，25页-30页"
    )


def test_保留原有加粗斜体():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:rPr>
                    <w:b/>
                </w:rPr>
                <w:t>宋文</w:t>
            </w:r>
            <w:r>
                <w:rPr>
                    <w:i/>
                </w:rPr>
                <w:t>《xxx》</w:t>
            </w:r>
            <w:r>
                <w:t>，pp25-30</w:t>
            </w:r>
        </w:p>
    """)

    安全替换段落文字(
        段落,
        "宋文《xxx》，pp25-30",
        "宋文《xxx》，25页-30页",
    )

    assert 段落.find(".//w:b", NS) is not None
    assert 段落.find(".//w:i", NS) is not None

    assert 获取段落文字(段落) == (
        "宋文《xxx》，25页-30页"
    )

    文字节点 = 段落.findall(".//w:t", NS)

    assert 文字节点[0].text == "宋文"
    assert 文字节点[1].text == "《xxx》"


def test_跨文字片段替换():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:t>pp</w:t>
            </w:r>
            <w:r>
                <w:t>25-30</w:t>
            </w:r>
        </w:p>
    """)

    安全替换段落文字(
        段落,
        "pp25-30",
        "25页-30页",
    )

    assert 获取段落文字(段落) == "25页-30页"


def test_保护脚注编号():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:footnoteRef/>
            </w:r>
            <w:r>
                <w:tab/>
            </w:r>
            <w:r>
                <w:t>pp25-30</w:t>
            </w:r>
        </w:p>
    """)

    安全替换段落文字(
        段落,
        "pp25-30",
        "25页-30页",
    )

    assert 段落.find(
        ".//w:footnoteRef", NS
    ) is not None

    assert 段落.find(
        ".//w:tab", NS
    ) is not None

    assert 获取段落文字(段落) == "25页-30页"


def test_不同格式时拒绝危险替换():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:rPr>
                    <w:b/>
                </w:rPr>
                <w:t>AB</w:t>
            </w:r>
            <w:r>
                <w:rPr>
                    <w:i/>
                </w:rPr>
                <w:t>CD</w:t>
            </w:r>
        </w:p>
    """)

    原始XML = etree.tostring(段落)

    with pytest.raises(ValueError):

        安全替换段落文字(
            段落, "ABCD", "XY"
        )

    assert etree.tostring(段落) == 原始XML


def test_原文不一致时拒绝修改():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:t>真实文字</w:t>
            </w:r>
        </w:p>
    """)

    with pytest.raises(ValueError):

        安全替换段落文字(
            段落,
            "错误文字",
            "新的文字",
        )

    assert 获取段落文字(段落) == "真实文字"


def test_保护复杂超链接结构():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:hyperlink>
                <w:r>
                    <w:t>pp25-30</w:t>
                </w:r>
            </w:hyperlink>
        </w:p>
    """)

    原始XML = etree.tostring(段落)

    with pytest.raises(ValueError):

        安全替换段落文字(
            段落,
            "pp25-30",
            "25页-30页",
        )

    assert etree.tostring(段落) == 原始XML


def test_真实文档引注规范化(tmp_path):

    输入路径 = "examples/footnote_test.docx"

    输出路径 = tmp_path / "规范化论文.docx"

    报告 = 规范化文档脚注(
        输入路径,
        "rules/citation_demo.json",
        输出路径,
    )

    assert 输出路径.is_file()
    assert 报告["脚注数量"] == 2

    with ZipFile(输入路径) as 原始文件:

        with ZipFile(输出路径) as 新文件:

            assert 新文件.testzip() is None

            assert (
                    原始文件.namelist()
                    == 新文件.namelist()
            )

            for 文件名 in 原始文件.namelist():

                if 文件名 != "word/footnotes.xml":

                    assert (
                            原始文件.read(文件名)
                            == 新文件.read(文件名)
                    )


def test_禁止覆盖原始文档():

    with pytest.raises(ValueError):

        规范化文档脚注(
            "examples/footnote_test.docx",
            "rules/citation_demo.json",
            "examples/footnote_test.docx",
        )


def test_重复规范化不再修改(tmp_path):

    第一次输出 = tmp_path / "第一次.docx"
    第二次输出 = tmp_path / "第二次.docx"

    规范化文档脚注(
        "examples/footnote_test.docx",
        "rules/citation_demo.json",
        第一次输出,
    )

    报告 = 规范化文档脚注(
        第一次输出,
        "rules/citation_demo.json",
        第二次输出,
    )

    assert 报告["修改段落数量"] == 0


def test_禁止覆盖已有输出(tmp_path):

    输出路径 = tmp_path / "已有文件.docx"

    输出路径.write_bytes(b"original")

    with pytest.raises(FileExistsError):

        规范化文档脚注(
            "examples/footnote_test.docx",
            "rules/citation_demo.json",
            输出路径,
        )

    assert 输出路径.read_bytes() == b"original"

def test_保留内部书签并修改文字():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:t>第25</w:t>
            </w:r>
            <w:bookmarkStart
                w:id="0"
                w:name="_GoBack"/>
            <w:bookmarkEnd w:id="0"/>
            <w:r>
                <w:t>页。</w:t>
            </w:r>
        </w:p>
    """)

    安全替换段落文字(
        段落,
        "第25页。",
        "25页。",
    )

    assert 获取段落文字(段落) == "25页。"

    assert 段落.find(
        "w:bookmarkStart", NS
    ) is not None

    assert 段落.find(
        "w:bookmarkEnd", NS
    ) is not None

    节点类型 = [
        etree.QName(节点).localname
        for 节点 in 段落
    ]

    assert 节点类型 == [
        "r",
        "bookmarkStart",
        "bookmarkEnd",
        "r",
    ]


def test_普通范围书签仍受保护():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:bookmarkStart
                w:id="1"
                w:name="Reference"/>
            <w:r>
                <w:t>第25页</w:t>
            </w:r>
            <w:bookmarkEnd w:id="1"/>
        </w:p>
    """)

    原始XML = etree.tostring(段落)

    with pytest.raises(ValueError):

        安全替换段落文字(
            段落,
            "第25页",
            "25页",
        )

    assert etree.tostring(段落) == 原始XML

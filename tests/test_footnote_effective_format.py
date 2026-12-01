
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from src.footnote_analyzer import (
    W,
    合并字体设置,
    合并文字格式,
    分析文字片段,
    分析脚注,
)


def test_直接字体覆盖主题字体():

    基础设置 = {
        "eastAsiaTheme": "minorEastAsia",
        "ascii": "Calibri",
    }

    覆盖设置 = {
        "eastAsia": "黑体",
    }

    结果 = 合并字体设置(
        基础设置, 覆盖设置
    )

    assert 结果["eastAsia"] == "黑体"
    assert 结果["ascii"] == "Calibri"
    assert "eastAsiaTheme" not in 结果


def test_未设置字号时保留继承字号():

    基础格式 = {
        "字体设置": {"eastAsia": "宋体"},
        "字号_pt": 9,
    }

    覆盖格式 = {
        "字体设置": {"eastAsia": "黑体"},
        "字号_pt": None,
    }

    结果 = 合并文字格式(
        基础格式, 覆盖格式
    )

    assert 结果["字体设置"]["eastAsia"] == "黑体"
    assert 结果["字号_pt"] == 9


def test_字符样式和直接格式共同覆盖():

    字符样式 = ET.fromstring(f"""
        <w:style xmlns:w="{W}"
                 w:type="character"
                 w:styleId="TestStyle">
            <w:rPr>
                <w:rFonts w:ascii="Arial"/>
                <w:sz w:val="20"/>
            </w:rPr>
        </w:style>
    """)

    文字节点 = ET.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:rPr>
                <w:rStyle w:val="TestStyle"/>
                <w:sz w:val="24"/>
            </w:rPr>
            <w:t>测试文字</w:t>
        </w:r>
    """)

    段落格式 = {
        "字体设置": {
            "eastAsia": "宋体",
            "ascii": "Calibri",
        },
        "字号_pt": 9,
    }

    结果 = 分析文字片段(
        文字节点,
        段落格式,
        {"TestStyle": 字符样式},
        {},
    )

    assert 结果["中文字体"] == "宋体"
    assert 结果["西文字体"] == "Arial"
    assert 结果["字号_pt"] == 12


def test_脚注混合格式与默认格式(tmp_path):

    文件路径 = tmp_path / "混合格式测试.docx"

    正文XML = f"""
        <w:document xmlns:w="{W}">
            <w:body>
                <w:p>
                    <w:r>
                        <w:footnoteReference w:id="1"/>
                    </w:r>
                </w:p>
            </w:body>
        </w:document>
    """

    脚注XML = f"""
        <w:footnotes xmlns:w="{W}">
            <w:footnote w:id="1">
                <w:p>
                    <w:r>
                        <w:t>普通文字</w:t>
                    </w:r>
                    <w:r>
                        <w:rPr>
                            <w:rFonts w:eastAsia="黑体"/>
                            <w:sz w:val="24"/>
                        </w:rPr>
                        <w:t>特殊文字</w:t>
                    </w:r>
                </w:p>
                <w:p>
                    <w:r>
                        <w:t>第二段文字</w:t>
                    </w:r>
                </w:p>
            </w:footnote>
        </w:footnotes>
    """

    样式XML = f"""
        <w:styles xmlns:w="{W}">
            <w:docDefaults>
                <w:rPrDefault>
                    <w:rPr>
                        <w:rFonts
                            w:eastAsia="宋体"
                            w:ascii="Calibri"/>
                        <w:sz w:val="18"/>
                    </w:rPr>
                </w:rPrDefault>
            </w:docDefaults>
        </w:styles>
    """

    with ZipFile(文件路径, "w") as 压缩包:
        压缩包.writestr(
            "word/document.xml", 正文XML
        )
        压缩包.writestr(
            "word/footnotes.xml", 脚注XML
        )
        压缩包.writestr(
            "word/styles.xml", 样式XML
        )

    结果 = 分析脚注(文件路径)

    assert len(结果) == 1

    脚注 = 结果[0]

    assert 脚注["存在混合格式"] is True
    assert 脚注["中文字体"] == "混合"
    assert 脚注["西文字体"] == "Calibri"
    assert 脚注["字号_pt"] == "混合"
    assert 脚注["段落数量"] == 2
    assert 脚注["文字片段数量"] == 3

    普通文字 = 脚注["段落"][0]["文字片段"][0]
    特殊文字 = 脚注["段落"][0]["文字片段"][1]

    assert 普通文字["中文字体"] == "宋体"
    assert 普通文字["字号_pt"] == 9

    assert 特殊文字["中文字体"] == "黑体"
    assert 特殊文字["字号_pt"] == 12

    assert (
            脚注["段落"][1]["文字片段"][0]["字号_pt"]
            == 9
    )

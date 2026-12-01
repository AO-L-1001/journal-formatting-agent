
import xml.etree.ElementTree as ET

from src.read_footnote_format import (
    W,
    读取文字直接格式,
    read_footnote_format,
)


def test_读取直接设置的字体字号():

    节点 = ET.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:rPr>
                <w:rFonts
                    w:eastAsia="黑体"
                    w:ascii="Arial"/>
                <w:sz w:val="24"/>
                <w:b/>
                <w:i w:val="0"/>
            </w:rPr>
            <w:t>测试文字</w:t>
        </w:r>
    """)

    结果 = 读取文字直接格式(节点)

    assert 结果["文字"] == "测试文字"
    assert 结果["字体设置"]["eastAsia"] == "黑体"
    assert 结果["字体设置"]["ascii"] == "Arial"
    assert 结果["字号_pt"] == 12
    assert 结果["加粗"] is True
    assert 结果["斜体"] is False


def test_未设置直接格式():

    节点 = ET.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:t>普通文字</w:t>
        </w:r>
    """)

    结果 = 读取文字直接格式(节点)

    assert 结果["字体设置"] == {}
    assert 结果["字号_pt"] is None
    assert 结果["加粗"] is None
    assert 结果["斜体"] is None


def test_主题字体和字符样式():

    节点 = ET.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:rPr>
                <w:rStyle w:val="FootnoteReference"/>
                <w:rFonts
                    w:asciiTheme="minorHAnsi"
                    w:eastAsiaTheme="minorEastAsia"/>
            </w:rPr>
            <w:t>主题字体测试</w:t>
        </w:r>
    """)

    结果 = 读取文字直接格式(节点)

    assert 结果["字符样式ID"] == "FootnoteReference"

    assert (
            结果["字体设置"]["asciiTheme"]
            == "minorHAnsi"
    )

    assert (
            结果["字体设置"]["eastAsiaTheme"]
            == "minorEastAsia"
    )


def test_读取真实文档脚注():

    结果 = read_footnote_format(
        "examples/footnote_test.docx"
    )

    assert len(结果) == 2

    for 脚注 in 结果:
        assert "Word内部ID" in 脚注
        assert "文字片段" in 脚注
        assert isinstance(脚注["文字片段"], list)

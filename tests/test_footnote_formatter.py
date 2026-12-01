
import json

import pytest

from zipfile import ZipFile
from lxml import etree

from src.footnote_analyzer import W, NS, 属性名

from src.footnote_formatter import (
    修改文字格式,
    修改脚注格式,
)


@pytest.fixture
def 测试文件(tmp_path):

    文档路径 = tmp_path / "原始论文.docx"
    规则路径 = tmp_path / "期刊规则.json"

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
                        <w:rPr>
                            <w:rFonts
                                w:eastAsia="黑体"/>
                            <w:b/>
                            <w:sz w:val="24"/>
                        </w:rPr>
                        <w:t>中文测试</w:t>
                    </w:r>
                    <w:r>
                        <w:rPr>
                            <w:rFonts
                                w:ascii="Calibri"/>
                            <w:i/>
                            <w:sz w:val="22"/>
                        </w:rPr>
                        <w:t>English Test</w:t>
                    </w:r>
                </w:p>
            </w:footnote>
        </w:footnotes>
    """

    with ZipFile(文档路径, "w") as 压缩包:

        压缩包.writestr(
            "word/document.xml", 正文XML
        )

        压缩包.writestr(
            "word/footnotes.xml", 脚注XML
        )

        压缩包.writestr(
            "word/media/test.bin", b"test-media"
        )

    规则路径.write_text(
        json.dumps({
            "期刊名称": "测试期刊",
            "脚注": {
                "中文字体": "宋体",
                "西文字体": "Times New Roman",
                "字号_pt": 9,
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    return 文档路径, 规则路径


def test_修改中文字体并移除主题设置():

    节点 = etree.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:rPr>
                <w:rFonts
                    w:eastAsiaTheme="minorEastAsia"
                    w:ascii="Arial"/>
            </w:rPr>
            <w:t>测试文字</w:t>
        </w:r>
    """)

    修改文字格式(
        节点, "中文字体", "宋体"
    )

    字体 = 节点.find(
        "w:rPr/w:rFonts", NS
    )

    assert 字体.get(
        属性名("eastAsia")
    ) == "宋体"

    assert 字体.get(
        属性名("eastAsiaTheme")
    ) is None

    assert 字体.get(
        属性名("ascii")
    ) == "Arial"


def test_修改字号时保留加粗格式():

    节点 = etree.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:rPr>
                <w:b/>
                <w:sz w:val="24"/>
            </w:rPr>
            <w:t>测试文字</w:t>
        </w:r>
    """)

    修改文字格式(
        节点, "字号_pt", 9
    )

    字号 = 节点.find("w:rPr/w:sz", NS)

    assert 字号.get(
        属性名("val")
    ) == "18"

    assert 节点.find(
        "w:rPr/w:b", NS
    ) is not None


def test_缺少文字属性时自动创建():

    节点 = etree.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:t>测试文字</w:t>
        </w:r>
    """)

    修改文字格式(
        节点, "字号_pt", 9
    )

    assert 节点.find(
        "w:rPr/w:sz", NS
    ).get(属性名("val")) == "18"

    assert 节点[0].tag == 属性名("rPr")


def test_完整格式修改与验证(
        测试文件, tmp_path
):

    文档路径, 规则路径 = 测试文件

    输出路径 = tmp_path / "修改后.docx"

    原始内容 = 文档路径.read_bytes()

    报告 = 修改脚注格式(
        文档路径,
        规则路径,
        输出路径,
    )

    assert 输出路径.is_file()

    assert 文档路径.read_bytes() == 原始内容

    assert 报告["修改项目数量"] == 4

    assert (
            报告["修改前统计"]["不符合数量"]
            == 4
    )

    assert (
            报告["修改后统计"]["不符合数量"]
            == 0
    )

    assert (
            报告["修改后统计"]["已判断项目符合率"]
            == 1.0
    )

    assert all(
        记录["验证状态"] == "符合"
        for 记录 in 报告["修改记录"]
    )

    with ZipFile(文档路径) as 原始文件:

        with ZipFile(输出路径) as 修改后文件:

            assert (
                    原始文件.namelist()
                    == 修改后文件.namelist()
            )

            for 文件名 in 原始文件.namelist():

                if 文件名 != "word/footnotes.xml":

                    assert (
                            原始文件.read(文件名)
                            == 修改后文件.read(文件名)
                    )

            根节点 = etree.fromstring(
                修改后文件.read(
                    "word/footnotes.xml"
                )
            )

            文字列表 = [
                节点.text
                for 节点 in 根节点.findall(
                    ".//w:t", NS
                )
            ]

            assert 文字列表 == [
                "中文测试",
                "English Test",
            ]

            assert 根节点.find(
                ".//w:b", NS
            ) is not None

            assert 根节点.find(
                ".//w:i", NS
            ) is not None


def test_禁止覆盖原始文件(测试文件):

    文档路径, 规则路径 = 测试文件

    with pytest.raises(ValueError):

        修改脚注格式(
            文档路径,
            规则路径,
            文档路径,
        )


def test_禁止覆盖已存在的输出文件(
        测试文件, tmp_path
):

    文档路径, 规则路径 = 测试文件

    输出路径 = tmp_path / "已存在.docx"

    输出路径.write_bytes(b"original")

    with pytest.raises(FileExistsError):

        修改脚注格式(
            文档路径,
            规则路径,
            输出路径,
        )

    assert 输出路径.read_bytes() == b"original"


def test_重复检查合规文件不再修改(
        测试文件, tmp_path
):

    文档路径, 规则路径 = 测试文件

    第一次输出 = tmp_path / "第一次.docx"
    第二次输出 = tmp_path / "第二次.docx"

    修改脚注格式(
        文档路径,
        规则路径,
        第一次输出,
    )

    报告 = 修改脚注格式(
        第一次输出,
        规则路径,
        第二次输出,
    )

    assert 报告["修改项目数量"] == 0

    with ZipFile(第一次输出) as 文件一:

        with ZipFile(第二次输出) as 文件二:

            assert (
                    文件一.read("word/footnotes.xml")
                    == 文件二.read("word/footnotes.xml")
            )


def test_修改失败时不生成最终文件(
        测试文件, tmp_path
):

    文档路径, 规则路径 = 测试文件

    输出路径 = tmp_path / "失败输出.docx"

    规则 = json.loads(
        规则路径.read_text(encoding="utf-8")
    )

    规则["脚注"]["字号_pt"] = 9.3

    规则路径.write_text(
        json.dumps(规则, ensure_ascii=False),
        encoding="utf-8",
    )

    原始内容 = 文档路径.read_bytes()

    with pytest.raises(ValueError):

        修改脚注格式(
            文档路径,
            规则路径,
            输出路径,
        )

    assert not 输出路径.exists()

    assert 文档路径.read_bytes() == 原始内容

    assert set(tmp_path.glob("*.docx")) == {
        文档路径
    }

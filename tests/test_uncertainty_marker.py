
import json

import pytest

from zipfile import ZipFile
from lxml import etree

from src.footnote_analyzer import W, NS, 属性名

from src.uncertainty_marker import (
    设置红色,
    标红段落文字,
    标记文档待确认事项,
)

from src.citation_replacer import (
    获取段落文字,
    规范化文档脚注,
)


def test_设置红色并保留原格式():

    节点 = etree.fromstring(f"""
        <w:r xmlns:w="{W}">
            <w:rPr>
                <w:b/>
                <w:color
                    w:val="000000"
                    w:themeColor="text1"/>
                <w:sz w:val="18"/>
            </w:rPr>
            <w:t>测试文字</w:t>
        </w:r>
    """)

    设置红色(节点)

    颜色 = 节点.find(
        "w:rPr/w:color", NS
    )

    assert 颜色.get(
        属性名("val")
    ) == "FF0000"

    assert 颜色.get(
        属性名("themeColor")
    ) is None

    assert 节点.find(
        "w:rPr/w:b", NS
    ) is not None

    assert 节点.find(
        "w:rPr/w:sz", NS
    ).get(属性名("val")) == "18"


def test_局部文字精确标红():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:rPr>
                    <w:sz w:val="18"/>
                </w:rPr>
                <w:t>宋文，pp30-25，2025年。</w:t>
            </w:r>
        </w:p>
    """)

    原文 = 获取段落文字(段落)

    标红段落文字(
        段落, "pp30-25"
    )

    assert 获取段落文字(段落) == 原文

    Run列表 = 段落.findall("w:r", NS)

    assert len(Run列表) == 3

    assert Run列表[1].find(
        "w:t", NS
    ).text == "pp30-25"

    assert Run列表[1].find(
        "w:rPr/w:color", NS
    ).get(属性名("val")) == "FF0000"

    for 索引 in (0, 2):

        assert Run列表[索引].find(
            "w:rPr/w:color", NS
        ) is None

    for 节点 in Run列表:

        assert 节点.find(
            "w:rPr/w:sz", NS
        ).get(属性名("val")) == "18"


def test_跨多个Run标红():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:rPr>
                    <w:b/>
                </w:rPr>
                <w:t>pp30</w:t>
            </w:r>
            <w:r>
                <w:rPr>
                    <w:i/>
                </w:rPr>
                <w:t>-25</w:t>
            </w:r>
        </w:p>
    """)

    标红段落文字(
        段落, "pp30-25"
    )

    assert 获取段落文字(
        段落
    ) == "pp30-25"

    颜色列表 = 段落.findall(
        ".//w:color", NS
    )

    assert len(颜色列表) == 2

    assert all(
        节点.get(
            属性名("val")
        ) == "FF0000"
        for 节点 in 颜色列表
    )

    assert 段落.find(
        ".//w:b", NS
    ) is not None

    assert 段落.find(
        ".//w:i", NS
    ) is not None


def test_找不到目标时保留原文():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:t>正常引注</w:t>
            </w:r>
        </w:p>
    """)

    原始XML = etree.tostring(段落)

    with pytest.raises(ValueError):

        标红段落文字(
            段落, "不存在的文字"
        )

    assert etree.tostring(段落) == 原始XML


def test_重复匹配时拒绝标红():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:t>pp30-25，pp30-25</w:t>
            </w:r>
        </w:p>
    """)

    原始XML = etree.tostring(段落)

    with pytest.raises(ValueError):

        标红段落文字(
            段落, "pp30-25"
        )

    assert etree.tostring(段落) == 原始XML


@pytest.fixture
def 异常引注文档(tmp_path):

    文件路径 = tmp_path / "异常引注.docx"

    正文XML = f"""
        <w:document xmlns:w="{W}">
            <w:body>
                <w:p>
                    <w:r>
                        <w:footnoteReference w:id="1"/>
                    </w:r>
                    <w:r>
                        <w:footnoteReference w:id="2"/>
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
                        <w:footnoteRef/>
                    </w:r>
                    <w:r>
                        <w:t>宋文《xxx》，pp30-25</w:t>
                    </w:r>
                </w:p>
            </w:footnote>
            <w:footnote w:id="2">
                <w:p>
                    <w:r>
                        <w:footnoteRef/>
                    </w:r>
                    <w:r>
                        <w:t>张三《xxx》，pp25-30</w:t>
                    </w:r>
                </w:p>
            </w:footnote>
        </w:footnotes>
    """

    with ZipFile(文件路径, "w") as 压缩包:

        压缩包.writestr(
            "word/document.xml", 正文XML
        )

        压缩包.writestr(
            "word/footnotes.xml", 脚注XML
        )

    return 文件路径


def test_完整规范化及标红流程(
        异常引注文档, tmp_path
):

    规范化路径 = tmp_path / "规范化.docx"
    报告路径 = tmp_path / "规范化报告.json"
    输出路径 = tmp_path / "标红结果.docx"

    原始内容 = 异常引注文档.read_bytes()

    规范化报告 = 规范化文档脚注(
        异常引注文档,
        "rules/citation_demo.json",
        规范化路径,
    )

    assert 规范化报告["修改段落数量"] == 1
    assert 规范化报告["待确认数量"] == 1

    报告路径.write_text(
        json.dumps(
            规范化报告,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    结果 = 标记文档待确认事项(
        规范化路径,
        报告路径,
        输出路径,
    )

    assert 结果["已标红数量"] == 1
    assert 结果["无法标红数量"] == 0

    assert 输出路径.is_file()

    assert (
            异常引注文档.read_bytes()
            == 原始内容
    )

    with ZipFile(输出路径) as 文件:

        根节点 = etree.fromstring(
            文件.read("word/footnotes.xml")
        )

        脚注列表 = 根节点.findall(
            "w:footnote", NS
        )

        第一条文字 = "".join(
            节点.text or ""
            for 节点 in 脚注列表[0].findall(
                ".//w:t", NS
            )
        )

        第二条文字 = "".join(
            节点.text or ""
            for 节点 in 脚注列表[1].findall(
                ".//w:t", NS
            )
        )

        assert 第一条文字 == "宋文《xxx》，pp30-25"

        assert 第二条文字 == "张三《xxx》，25页-30页"

        assert len(
            根节点.findall(
                ".//w:footnoteRef", NS
            )
        ) == 2

        红色文字 = []

        for Run in 脚注列表[0].findall(
                ".//w:r", NS
        ):

            颜色 = Run.find(
                "w:rPr/w:color", NS
            )

            if (
                    颜色 is not None
                    and 颜色.get(
                属性名("val")
            ) == "FF0000"
            ):

                红色文字.append(
                    Run.find("w:t", NS).text
                )

        assert 红色文字 == ["pp30-25"]


def test_没有待确认事项时不修改XML(
        异常引注文档, tmp_path
):

    报告路径 = tmp_path / "空报告.json"
    输出路径 = tmp_path / "输出.docx"

    报告路径.write_text(
        json.dumps({
            "待确认事项": [],
        }),
        encoding="utf-8",
    )

    结果 = 标记文档待确认事项(
        异常引注文档,
        报告路径,
        输出路径,
    )

    assert 结果["已标红数量"] == 0

    with ZipFile(异常引注文档) as 原文件:

        with ZipFile(输出路径) as 新文件:

            for 文件名 in 原文件.namelist():

                assert (
                        原文件.read(文件名)
                        == 新文件.read(文件名)
                )


def test_无法定位的事项进入清单(
        异常引注文档, tmp_path
):

    报告路径 = tmp_path / "报告.json"
    输出路径 = tmp_path / "输出.docx"

    报告路径.write_text(
        json.dumps({
            "待确认事项": [{
                "Word内部ID": "999",
                "段落序号": 1,
                "原文": "pp30-25",
            }],
        }),
        encoding="utf-8",
    )

    结果 = 标记文档待确认事项(
        异常引注文档,
        报告路径,
        输出路径,
    )

    assert 结果["已标红数量"] == 0
    assert 结果["无法标红数量"] == 1

    assert (
            结果["待确认事项"][0]["标记状态"]
            == "无法标红"
    )


def test_禁止覆盖原始文件(
        异常引注文档, tmp_path
):

    with pytest.raises(ValueError):

        标记文档待确认事项(
            异常引注文档,
            tmp_path / "报告.json",
            异常引注文档,
            )

def test_包含内部书签时正常标红():

    段落 = etree.fromstring(f"""
        <w:p xmlns:w="{W}">
            <w:r>
                <w:t>宋文，pp30</w:t>
            </w:r>
            <w:bookmarkStart
                w:id="0"
                w:name="_GoBack"/>
            <w:bookmarkEnd w:id="0"/>
            <w:r>
                <w:t>-25。</w:t>
            </w:r>
        </w:p>
    """)

    原文 = 获取段落文字(段落)

    标红段落文字(
        段落,
        "pp30-25",
    )

    assert 获取段落文字(段落) == 原文

    assert 段落.find(
        "w:bookmarkStart", NS
    ) is not None

    assert 段落.find(
        "w:bookmarkEnd", NS
    ) is not None

    红色文字 = []

    for 节点 in 段落.findall("w:r", NS):

        颜色 = 节点.find(
            "w:rPr/w:color", NS
        )

        if (
                颜色 is not None
                and 颜色.get(
            属性名("val")
        ) == "FF0000"
        ):

            红色文字.append(
                节点.find("w:t", NS).text
            )

    assert "".join(红色文字) == "pp30-25"

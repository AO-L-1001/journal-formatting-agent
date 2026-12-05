
from src.tools import (
    获取工具列表,
    获取工具定义,
    调用工具,
)


def test_获取已注册工具():

    工具列表 = 获取工具列表()

    工具ID列表 = {
        工具["工具ID"]
        for 工具 in 工具列表
    }

    assert 工具ID列表 == {
        "analyze_footnotes",
        "check_footnotes",
        "format_footnotes",
        "normalize_citation",
        "normalize_document_citations",
    }


def test_Function_Calling工具定义():

    定义列表 = 获取工具定义()

    assert len(定义列表) == 5

    for 定义 in 定义列表:

        assert "name" in 定义
        assert "description" in 定义
        assert 定义["strict"] is True

        参数 = 定义["parameters"]

        assert 参数["type"] == "object"

        assert 参数["additionalProperties"] is False

        assert set(参数["required"]) == set(
            参数["properties"]
        )


def test_调用不存在的工具():

    结果 = 调用工具(
        "unknown_tool",
        {},
    )

    assert 结果["执行成功"] is False
    assert 结果["结果"] is None
    assert 结果["错误"]["类型"] == "ValueError"

    assert "未注册" in 结果["错误"]["信息"]


def test_缺少必要参数():

    结果 = 调用工具(
        "analyze_footnotes",
        {},
    )

    assert 结果["执行成功"] is False

    assert "缺少必要参数" in 结果["错误"]["信息"]


def test_拒绝未知参数():

    结果 = 调用工具(
        "analyze_footnotes",
        {
            "文件路径": "examples/footnote_test.docx",
            "未知参数": "测试",
        },
    )

    assert 结果["执行成功"] is False

    assert "未知参数" in 结果["错误"]["信息"]


def test_参数类型和空值检查():

    for 错误值 in (123, None, [], ""):

        结果 = 调用工具(
            "analyze_footnotes",
            {"文件路径": 错误值},
        )

        assert 结果["执行成功"] is False

        assert 结果["错误"] is not None


def test_底层文件异常转换(tmp_path):

    结果 = 调用工具(
        "analyze_footnotes",
        {
            "文件路径": str(
                tmp_path / "不存在.docx"
            )
        },
    )

    assert 结果["执行成功"] is False

    assert (
            结果["错误"]["类型"]
            == "FileNotFoundError"
    )


def test_三个工具完整调用(tmp_path):

    原始路径 = "examples/footnote_test.docx"

    规则路径 = "rules/footnote_demo.json"

    输出路径 = tmp_path / "工具调用结果.docx"

    分析结果 = 调用工具(
        "analyze_footnotes",
        {
            "文件路径": 原始路径,
        },
    )

    assert 分析结果["执行成功"] is True

    assert len(分析结果["结果"]) == 2

    检查结果 = 调用工具(
        "check_footnotes",
        {
            "文件路径": 原始路径,
            "规则路径": 规则路径,
        },
    )

    assert 检查结果["执行成功"] is True

    修改结果 = 调用工具(
        "format_footnotes",
        {
            "输入路径": 原始路径,
            "规则路径": 规则路径,
            "输出路径": str(输出路径),
        },
    )

    assert 修改结果["执行成功"] is True

    assert 输出路径.is_file()

    assert (
            修改结果["结果"]["修改后统计"]
            ["不符合数量"] == 0
    )

    assert (
            修改结果["结果"]["修改项目数量"]
            == 检查结果["结果"]["检查统计"]["不符合数量"]
    )

def test_调用引注规范化工具():

    结果 = 调用工具(
        "normalize_citation",
        {
            "原始文本": "宋文《xxx》，pp25-30",
            "规则路径": "rules/citation_demo.json",
        },
    )

    assert 结果["执行成功"] is True

    assert (
            结果["结果"]["规范化文本"]
            == "宋文《xxx》，25页-30页"
    )

    assert 结果["结果"]["修改数量"] == 1

def test_调用文档引注规范化工具(tmp_path):

    输出路径 = tmp_path / "引注规范化.docx"

    结果 = 调用工具(
        "normalize_document_citations",
        {
            "输入路径": "examples/footnote_test.docx",
            "规则路径": "rules/citation_demo.json",
            "输出路径": str(输出路径),
        },
    )

    assert 结果["执行成功"] is True
    assert 输出路径.is_file()
    assert 结果["结果"]["脚注数量"] == 2

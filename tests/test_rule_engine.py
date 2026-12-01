
import json

import pytest

from src.rule_engine import (
    标准化字体名称,
    加载期刊规则,
    判断格式,
    检查脚注格式,
    生成检查统计,
    检查文档,
)


def test_中英文字体名称统一():

    assert 标准化字体名称("宋体") == "simsun"

    assert 标准化字体名称("SimSun") == "simsun"

    assert (
            标准化字体名称(" TIMES NEW ROMAN ")
            == "times new roman"
    )

    assert (
            判断格式("中文字体", "SimSun", "宋体")
            == "符合"
    )


def test_格式检查状态():

    assert 判断格式("字号_pt", 9, 9) == "符合"

    assert 判断格式("字号_pt", 12, 9) == "不符合"

    assert (
            判断格式("字号_pt", None, 9)
            == "无法判断"
    )

    assert (
            判断格式("字号_pt", 12, None)
            == "不检查"
    )


def test_加载期刊规则(tmp_path):

    路径 = tmp_path / "test.json"

    规则 = {
        "期刊名称": "测试期刊",
        "脚注": {
            "中文字体": "宋体",
            "字号_pt": 9,
        },
    }

    路径.write_text(
        json.dumps(规则, ensure_ascii=False),
        encoding="utf-8",
    )

    assert 加载期刊规则(路径) == 规则


def test_不存在的规则文件(tmp_path):

    with pytest.raises(FileNotFoundError):

        加载期刊规则(
            tmp_path / "不存在.json"
        )


def test_不支持的规则应报错(tmp_path):

    路径 = tmp_path / "错误规则.json"

    路径.write_text(
        json.dumps({
            "期刊名称": "测试期刊",
            "脚注": {
                "未知属性": "测试",
            },
        }),
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        加载期刊规则(路径)


def test_脚注逐片段格式检查():

    分析结果 = [{
        "脚注序号": 1,
        "Word内部ID": "5",
        "段落": [{
            "段落序号": 1,
            "文字片段": [
                {
                    "文字": "中文测试",
                    "中文字体": "宋体",
                    "西文字体": "Arial",
                    "字号_pt": 9,
                },
                {
                    "文字": "English",
                    "中文字体": "黑体",
                    "西文字体": "Calibri",
                    "字号_pt": 12,
                },
                {
                    "文字": "未知格式",
                    "中文字体": None,
                    "西文字体": None,
                    "字号_pt": 9,
                },
            ],
        }],
    }]

    规则 = {
        "中文字体": "宋体",
        "西文字体": "Times New Roman",
        "字号_pt": 9,
    }

    结果 = 检查脚注格式(
        分析结果, 规则
    )

    统计 = 生成检查统计(结果)

    assert 统计["检查总数"] == 6
    assert 统计["符合数量"] == 3
    assert 统计["不符合数量"] == 2
    assert 统计["无法判断数量"] == 1

    assert (
            统计["已判断项目符合率"] == 0.6
    )

    不符合项目 = [
        记录 for 记录 in 结果
        if 记录["检查状态"] == "不符合"
    ]

    assert all(
        记录["文字"] == "English"
        for 记录 in 不符合项目
    )

    assert all(
        记录["文字片段序号"] == 2
        for 记录 in 不符合项目
    )


def test_无检查项目时不计算符合率():

    统计 = 生成检查统计([])

    assert 统计["检查总数"] == 0

    assert 统计["已判断项目符合率"] is None


def test_真实文档规则检查():

    报告 = 检查文档(
        "examples/footnote_test.docx",
        "rules/footnote_demo.json",
    )

    assert 报告["期刊名称"] == "示例期刊"
    assert 报告["脚注数量"] == 2

    统计 = 报告["检查统计"]

    assert 统计["检查总数"] > 0

    assert 统计["检查总数"] == (
            统计["符合数量"]
            + 统计["不符合数量"]
            + 统计["无法判断数量"]
    )

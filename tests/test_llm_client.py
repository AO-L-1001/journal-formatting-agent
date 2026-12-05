
import pytest

from types import SimpleNamespace
from unittest.mock import Mock

from src.llm_client import (
    模型客户端,
    模型输出错误,
    引注分析结果,
    分析引注语义,
)


def 创建模拟客户端(
        原文依据="宋文",
        状态="completed",
        是否返回结果=True,
):
    """构造模拟 API 客户端，不发送网络请求。"""

    模拟结果 = 引注分析结果(
        文献类型="书籍",
        事实字段=[
            {
                "字段名称": "作者",
                "字段内容": "宋文",
                "原文依据": 原文依据,
            }
        ],
        判断状态="明确",
        待确认事项=[],
    )

    模拟客户端 = Mock()

    模拟客户端.responses.parse.return_value = (
        SimpleNamespace(
            status=状态,
            output_parsed=(
                模拟结果 if 是否返回结果 else None
            ),
            usage=SimpleNamespace(
                input_tokens=100,
                output_tokens=50,
                total_tokens=150,
            ),
        )
    )

    return 模型客户端(
        客户端=模拟客户端,
        模型名称="test-model",
    )


def test_正常结构化输出():

    客户端 = 创建模拟客户端()

    结果 = 分析引注语义(
        "宋文《xxx》，pp25-30",
        客户端,
    )

    assert 结果["模型名称"] == "test-model"

    assert (
            结果["结果"]["判断状态"]
            == "明确"
    )

    assert (
            结果["结果"]["事实字段"][0]["字段内容"]
            == "宋文"
    )


def test_Token用量记录():

    客户端 = 创建模拟客户端()

    结果 = 分析引注语义(
        "宋文《xxx》",
        客户端,
    )

    assert 结果["Token用量"] == {
        "输入": 100,
        "输出": 50,
        "总计": 150,
    }


def test_原文依据不存在时需要确认():

    客户端 = 创建模拟客户端(
        原文依据="不存在的信息"
    )

    结果 = 分析引注语义(
        "宋文《xxx》",
        客户端,
    )

    assert (
            结果["结果"]["判断状态"]
            == "需要确认"
    )

    assert len(
        结果["结果"]["待确认事项"]
    ) == 1


def test_拒绝空引注():

    客户端 = 创建模拟客户端()

    with pytest.raises(ValueError):

        分析引注语义(
            "   ",
            客户端,
        )

    客户端.客户端.responses.parse.assert_not_called()


def test_模型未完成时抛出异常():

    客户端 = 创建模拟客户端(
        状态="incomplete"
    )

    with pytest.raises(模型输出错误):

        分析引注语义(
            "宋文《xxx》",
            客户端,
        )


def test_缺少有效输出时抛出异常():

    客户端 = 创建模拟客户端(
        是否返回结果=False
    )

    with pytest.raises(模型输出错误):

        分析引注语义(
            "宋文《xxx》",
            客户端,
        )


def test_API请求参数正确():

    客户端 = 创建模拟客户端()

    分析引注语义(
        "宋文《xxx》",
        客户端,
    )

    请求参数 = (
        客户端.客户端.responses.parse
        .call_args.kwargs
    )

    assert 请求参数["model"] == "test-model"

    assert 请求参数["store"] is False

    assert (
            请求参数["text_format"]
            is 引注分析结果
    )

    assert (
            请求参数["input"][0]["role"]
            == "system"
    )

    assert (
            请求参数["input"][1]["role"]
            == "user"
    )

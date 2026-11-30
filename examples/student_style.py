"""价格格式化工具模块。

这个模块提供了一系列用于格式化价格的工具函数。
作者：新手工程师
创建日期：2026-11-29
最后修改：2026-11-29
版本：1.0.0
"""

# 导入标准库
import re  # 导入正则表达式模块，用于后续的匹配操作
from decimal import Decimal  # 导入 Decimal，用于精确的金额计算
from typing import Optional  # 导入 Optional 类型，用于表示可选参数


# 定义默认货币符号常量
DEFAULT_CURRENCY = "¥"  # 默认货币符号是人民币符号
# 定义默认小数位数常量
DEFAULT_DECIMALS = 2  # 默认保留两位小数
# 定义千分位分隔符常量
THOUSANDS_SEPARATOR = ","  # 千分位分隔符使用逗号
# 下面开始定义函数
# 第一个函数是 format_price，第二个函数是 format_price_list
# 这两个函数都用到了上面定义的常量


def format_price(amount, currency=None, decimals=None, use_thousands_separator=None):
    """格式化价格。

    这个函数接收一个金额，然后把它格式化成带货币符号的字符串。
    比如输入 1234567.8，会返回“¥1,234,567.80”。

    参数：
        amount: 金额，可以是 int、float、str 或者 Decimal 类型。
        currency: 货币符号，默认是人民币符号 ¥。
        decimals: 小数位数，默认是 2 位。
        use_thousands_separator: 是否使用千分位分隔符，默认是 True。

    返回：
        格式化后的价格字符串。

    异常：
        ValueError: 如果金额无法解析成数字，就会抛出这个异常。
        TypeError: 如果传入的金额类型不支持，也会抛出这个异常。
    """
    # 如果 currency 参数是 None，就使用默认货币符号
    if currency is None:
        currency = DEFAULT_CURRENCY  # 使用默认货币符号
    # 如果 decimals 参数是 None，就使用默认小数位数
    if decimals is None:
        decimals = DEFAULT_DECIMALS  # 使用默认小数位数
    # 如果 use_thousands_separator 参数是 None，就默认使用千分位分隔符
    if use_thousands_separator is None:
        use_thousands_separator = True  # 默认使用千分位分隔符

    # 尝试把金额转成 Decimal 类型
    try:
        # 先把 amount 转成字符串，再转成 Decimal，避免 float 精度问题
        value = Decimal(str(amount))
        # 转换成功，继续往下走
    except Exception as e:
        # 如果转换失败，抛出 ValueError，告诉调用者金额格式不对
        raise ValueError(f"金额格式不对：{amount}") from e

    # 根据小数位数生成格式字符串，例如 decimals=2 时生成 "{:,.2f}"
    if use_thousands_separator:
        # 使用千分位分隔符进行格式化
        formatted_number = f"{value:,.{decimals}f}"
    else:
        # 不使用千分位分隔符进行格式化
        formatted_number = f"{value:.{decimals}f}"

    # 把货币符号拼在数字前面，然后返回结果
    result = f"{currency}{formatted_number}"
    # 拼接完成
    # 返回最终的格式化结果
    return result


def format_price_list(prices, currency=None):
    """批量格式化价格列表。

    遍历传入的价格列表，对每一个价格调用 format_price 进行格式化，
    最后返回格式化后的字符串列表。

    参数：
        prices: 价格列表。
        currency: 货币符号。

    返回：
        格式化后的价格字符串列表。
    """
    # 创建一个空列表，用于存放格式化后的结果
    results = []
    # 注意：这个函数不会修改传入的列表
    # 如果列表是空的，返回的也是空列表
    # 遍历价格列表中的每一个价格
    for price in prices:
        # 调用 format_price 格式化当前价格
        formatted = format_price(price, currency=currency)
        # 把格式化后的结果追加到结果列表中
        results.append(formatted)
    # 返回结果列表
    return results


# TODO: 以后可能要支持更多货币的本地化格式，比如美元、欧元、日元等
# FIXME: 负数金额的显示方式还没定，现在是 ¥-1,234.00，可能需要改成 -¥1,234.00
# TODO: 考虑加一个缓存，提高批量格式化的性能

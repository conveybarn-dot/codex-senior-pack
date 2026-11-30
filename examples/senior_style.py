"""价格格式化：把金额转成带货币符号的字符串，例如 1234567.8 -> ¥1,234,567.80。"""

from decimal import Decimal


def format_price(amount, currency="¥", decimals=2):
    # 用 str() 中转再转 Decimal：直接 Decimal(float) 会带入二进制浮点误差。
    try:
        value = Decimal(str(amount))
    except Exception as e:
        raise ValueError(f"金额格式不对：{amount}") from e
    return f"{currency}{value:,.{decimals}f}"


def format_price_list(prices, currency="¥"):
    return [format_price(price, currency=currency) for price in prices]

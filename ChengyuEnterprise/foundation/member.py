"""会员台价格和促销规则。"""

import ctypes as ct

from .abi import Amount, Record, Status, check, entry


class _Inputs(Record):
    _fields_ = [
        ("gross", Amount),
        ("tier", ct.c_int32),
        ("rate_bp", ct.c_int32),
        ("threshold", Amount),
        ("fixed", Amount),
        ("cap", Amount),
        ("points", Amount),
        ("point_value", Amount),
        ("earn_unit", Amount),
        ("member_bp", ct.c_int32),
    ]


class _Response(Record):
    _fields_ = [
        ("gross", Amount),
        ("member_discount", Amount),
        ("campaign_discount", Amount),
        ("points_used", Amount),
        ("points_amount", Amount),
        ("discount", Amount),
        ("net", Amount),
        ("earned", Amount),
        ("eligible", ct.c_int32),
    ]


class _Grade(Record):
    _fields_ = [
        ("tier", ct.c_int32),
        ("rate", ct.c_int32),
        ("earn_bp", ct.c_int32),
        ("welcome", ct.c_int32),
        ("months", ct.c_int32),
        ("carry_cap", ct.c_int32),
    ]


def grade(tier: int) -> dict:
    read = entry("cy_retail_grade", Status, ct.c_int32, ct.POINTER(_Grade))
    result = _Grade()
    check(read(tier, ct.byref(result)))
    return result.as_dict()


def member_offer(
    gross: int, tier: int = 0, threshold: int = 0, rate_bp: int = 0, fixed: int = 0,
    cap: int = 0, points: int = 0, *, point_value: int = 1, earn_unit: int = 100,
    member_bp: int = -1,
) -> dict:
    """依次应用等级、活动和积分抵扣。积分赠送基数是最后实付。"""
    parameters = _Inputs(
        gross, tier, rate_bp, threshold, fixed, cap, points, point_value, earn_unit, member_bp
    )
    response = _Response()
    offer = entry("cy_retail_offer", Status, ct.POINTER(_Inputs), ct.POINTER(_Response))
    check(offer(ct.byref(parameters), ct.byref(response)))
    data = response.as_dict()
    data["eligible"] = bool(response.eligible)
    return data

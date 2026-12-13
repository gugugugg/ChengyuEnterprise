"""集团开账折算率。店价基于商品部发行的目录折算，日常收单使用交易日牌价。"""

from decimal import Decimal, ROUND_HALF_UP

PER_UNIT={'CNY':'1.000000','USD':'7.100000','JPY':'0.047000'}
TENDER={'CN':'CNY','US':'USD','JP':'JPY'}
UNITS={'CNY':100,'USD':100,'JPY':1}
DISPLAY={'CNY':'人民币','JPY':'日元','USD':'美元'}
BASIS={'JPY':Decimal('0.01')/Decimal('0.047'),'USD':1/Decimal('7.1'),'CNY':Decimal(1)}


def catalogue_value(amount,currency):
    if currency=='CNY':
        return amount
    return int((Decimal(amount)*BASIS[currency]).quantize(1,rounding=ROUND_HALF_UP))


def band(group,category,domestic):
    if group=='CN':
        return domestic
    if group=='JP':
        reduced={'粮油米面','新鲜果蔬','冷冻食品','肉禽水产','冷藏乳品','休闲零食','现烤烘焙'}
        return 800 if category in reduced else 1000
    exempt={'新鲜果蔬','肉禽水产','冷藏乳品','粮油米面'}
    return 0 if category in exempt else 875

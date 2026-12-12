"""Read and change NVIDIA board power limits through the installed driver."""
from i18n import tr
from services import nvidia

import csv
from dataclasses import dataclass
from decimal import Decimal
import re


@dataclass(frozen=True)
class GPU:
    index: str
    name: str
    uuid: str
    draw: Decimal | None
    current: Decimal | None
    default: Decimal | None
    minimum: Decimal | None
    maximum: Decimal | None

    @property
    def adjustable(self):
        return (self.current is not None and self.minimum is not None
                and self.maximum is not None and self.minimum < self.maximum)

    def accepts(self, watts):
        return (self.adjustable and watts is not None and watts.is_finite()
                and self.minimum <= watts <= self.maximum)


def watts_value(value):
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,3})?", value):
        return None
    return Decimal(value)


def query_gpus():
    return parse_gpus(nvidia.query_csv())


def parse_gpus(output):
    cards = []
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if not row:
            continue
        if len(row) != 8 or not row[0].strip().isdigit() or not re.fullmatch(
            r"GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", row[2].strip()
        ):
            raise RuntimeError(tr('无法解析 NVIDIA 驱动返回的显卡数据。'))
        index, name, uuid, *values = (value.strip() for value in row)
        cards.append(GPU(index, name, uuid, *(watts_value(value) for value in values)))
    return cards


def set_power_limit(uuid, target):
    card = next((item for item in query_gpus() if item.uuid == uuid), None)
    if card is None or not card.accepts(target):
        raise RuntimeError(tr('显卡已变化，或目标值超出驱动允许的范围。请刷新后重试。'))
    if card.current != target:
        nvidia.apply_limit(card.uuid, target)
    cards = query_gpus()
    actual = next((item.current for item in cards if item.uuid == uuid), None)
    if actual != target:
        raise RuntimeError(tr('请求 {0} W，驱动读回 {1}。', target, actual if actual is not None else tr('不可用')))
    return cards

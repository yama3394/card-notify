"""PayPayカードの「利用速報」メールパーサ。

PayPayカードの利用速報は SMCC/JCB と違い「◇利用金額：」のような見出し語を
持たず、本文の先頭付近に

    PayPayカード（Visa）利用速報

    （利用先）
    2026年10月3日 11:34
    2,750円

という「利用先 → 日時 → 金額」の3行が並ぶだけの書式になっている。HTML版を
gmail_fetcher._html_to_text で変換した場合も同じ並び（金額は `2,750 円` のように
数字と「円」の間に空白が入る）になるため、見出し語ではなくこの並びそのものを
1つの正規表現で読む。請求金額のお知らせ・本人認証のお願い等の他の通知は
件名フィルタ(subject_contains='利用速報')で除外する。
"""
import re
import unicodedata
from datetime import date

from .base import CardParser, ParseResult, register

_SP = r"[ \t　]*"   # 行頭・行末の空白（全角スペース含む）
_BLANK = rf"(?:{_SP}\r?\n)*"  # 間に挟まる空行

# 「利用速報」行 → 利用先 → 日時 → 金額 の並びを1回で読む。日時の行が直後に
# 続かない「利用速報」（HTML版冒頭のタイトル等）は自然にマッチしない。
_FLASH_RE = re.compile(
    rf"利用速報{_SP}\r?\n{_BLANK}"
    rf"{_SP}(?P<store>[^\s][^\r\n]*?){_SP}\r?\n{_BLANK}"
    rf"{_SP}(?P<y>[0-9０-９]{{4}})年(?P<m>[0-9０-９]{{1,2}})月(?P<d>[0-9０-９]{{1,2}})日"
    rf"{_SP}[0-9０-９]{{1,2}}[:：][0-9０-９]{{2}}{_SP}\r?\n{_BLANK}"
    rf"{_SP}(?P<amount>[0-9０-９][0-9０-９,，]*){_SP}円"
)

_DECLINED_RE = re.compile(r"(いただけ|頂け)(なかった|ませんでした)")


def _is_cancellation(text: str) -> bool:
    # PayPayカードの利用速報で取消を知らせる書式は確認できていないため、
    # 取消としては扱わない（取消は請求明細側で反映される）。
    return False


def _is_ignorable(text: str) -> bool:
    head = text[:500]
    return bool("利用不可" in head or _DECLINED_RE.search(head))


class PayPayCardParser(CardParser):
    """見出し語を持たない利用速報の書式に合わせて parse() だけ差し替える。"""

    def parse(self, text: str) -> ParseResult | None:
        m = _FLASH_RE.search(text)
        if not m:
            return None
        nk = lambda s: unicodedata.normalize("NFKC", s)  # noqa: E731
        amount = int(nk(m.group("amount")).replace(",", ""))
        if not amount:
            return None
        y, mo, d = (int(nk(m.group(k))) for k in ("y", "m", "d"))
        try:
            ymd = date(y, mo, d).isoformat()
        except ValueError:
            return None  # 実在しない日付は登録しない（後段の日付処理が例外になるため）
        return ParseResult(
            amount=amount,
            currency="JPY",
            date=ymd,
            store=m.group("store").strip(),
        )


register(PayPayCardParser(
    key="paypay",
    label="PayPayカード",
    from_addrs=["paypay-card.co.jp"],
    subject_contains="利用速報",
    # 見出し語は持たない書式のため未使用（parse() を差し替えている）
    amount_markers=[],
    date_markers=[],
    store_patterns=[],
    is_cancellation=_is_cancellation,
    is_ignorable=_is_ignorable,
    # 件名フィルタで概ね除外済みだが保険で明示除外
    ignore_subjects=["請求金額", "請求予定金額", "本人認証"],
    strict_amount=True,  # 本文の並びが読めなければ拾い読みしない（幽霊取引防止）
))

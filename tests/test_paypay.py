"""PayPayカード「利用速報」パーサの解釈テスト。本文サンプルはダミー値。"""
import parsers

paypay = parsers.get("paypay")

# text/plain 版（実メールの並びを保ったまま利用先・日時・金額をダミー化）
PAYPAY_PLAIN = """\
PayPayカード（Visa）利用速報

テスト商店
2026年10月3日 11:34
2,750円

PayPayで取引履歴とポイントを確認
https://example.com/

この利用に心あたりがない場合、
まずは解決方法をご確認ください

━━━━━━━━━━━━━━━━━━━━
PayPayポイント※の基本付与率が2倍に
基本付与率が、PayPay残高利用の0.5％に比べて、2倍の1％に
"""

# text/html 版を gmail_fetcher._html_to_text に通した後の形（行頭末に空白が残り、
# 金額と「円」の間にも空白が入る。冒頭にタイトルの「利用速報」も現れる）
PAYPAY_FROM_HTML = (
    " PayPayカード 利用速報 \n"
    " ご利用内容を確認ください \n"
    " PayPayカード（Visa）\n"
    "利用速報 \n"
    " \n"
    " ダミーストア 食品 \n"
    " 2026年12月6日 5:02 \n"
    " 6,433 円 \n"
    " PayPayで取引履歴とポイントを確認 \n"
    " 0.5％に比べて、2倍の1％に\n"
)

# 請求金額のお知らせ（取引ではない。並びが利用速報と異なるので読まない）
PAYPAY_BILLING = """\
※ 請求がない方にもご案内しています。
2026年11月 請求金額のお知らせ
確定
12345 円
利用カード PayPayカード（Visa）
支払い日 2026年11月27日（金）
"""


class TestParse:
    def test_plain(self):
        r = paypay.parse(PAYPAY_PLAIN)
        assert (r.amount, r.currency, r.date, r.store) == (2750, "JPY", "2026-10-03", "テスト商店")

    def test_html_converted(self):
        r = paypay.parse(PAYPAY_FROM_HTML)
        assert (r.amount, r.currency, r.date, r.store) == (6433, "JPY", "2026-12-06", "ダミーストア 食品")

    def test_store_with_fullwidth_brackets_kept_as_is(self):
        text = "PayPayカード（Visa）利用速報\n\nダミー通販（新経路）\n2026年9月6日 11:39\n3,320円\n"
        assert paypay.parse(text).store == "ダミー通販（新経路）"

    def test_small_amount_without_comma(self):
        text = "PayPayカード（Visa）利用速報\n\nダミー店\n2026年12月7日 23:02\n847円\n"
        r = paypay.parse(text)
        assert (r.amount, r.date) == (847, "2026-12-07")

    def test_fullwidth_digits(self):
        text = "PayPayカード（Visa）利用速報\n\nダミー店\n２０２６年１２月７日 ２３：０２\n１，２００円\n"
        r = paypay.parse(text)
        assert (r.amount, r.date) == (1200, "2026-12-07")

    def test_crlf(self):
        text = "PayPayカード（Visa）利用速報\r\n\r\nダミー店\r\n2026年12月7日 23:02\r\n500円\r\n"
        r = paypay.parse(text)
        assert (r.amount, r.store) == (500, "ダミー店")

    def test_invalid_date_not_parsed(self):
        text = "PayPayカード（Visa）利用速報\n\nダミー店\n2026年13月45日 10:00\n500円\n"
        assert paypay.parse(text) is None

    def test_parse_all_returns_one(self):
        assert [r.amount for r in paypay.parse_all(PAYPAY_PLAIN)] == [2750]


class TestNotATransaction:
    def test_billing_notice_not_parsed(self):
        assert paypay.parse(PAYPAY_BILLING) is None

    def test_promo_amount_not_picked_up(self):
        # 並びが読めなければ本文中の「¥1,000」等を拾い読みしない（幽霊取引の防止）
        assert paypay.parse("PayPayポイント ¥1,000 相当プレゼント！\n2,000円以上のご利用で") is None

    def test_empty(self):
        assert paypay.parse("") is None
        assert paypay.parse_all("") == []


class TestFlags:
    def test_normal_not_cancellation(self):
        assert paypay.is_cancellation(PAYPAY_PLAIN) is False

    def test_normal_not_ignorable(self):
        assert paypay.is_ignorable(PAYPAY_PLAIN) is False
        assert paypay.is_ignorable(PAYPAY_FROM_HTML) is False

    def test_declined_ignorable(self):
        assert paypay.is_ignorable("カードがご利用いただけませんでした\nダミー店\n500円\n") is True

    def test_subject_filters(self):
        assert paypay.subject_contains == "利用速報"
        assert "PayPayカード（Visa）利用速報".find(paypay.subject_contains) >= 0
        for s in ("請求金額", "請求予定金額", "本人認証"):
            assert s in paypay.ignore_subjects
        assert any(a in "paypaycard-info@mail.paypay-card.co.jp" for a in paypay.from_addrs)


class TestRegistry:
    def test_registered_after_builtin(self):
        keys = parsers.type_keys()
        assert parsers.type_labels()["paypay"] == "PayPayカード"
        # smcc/jcb（明示 import）の後、cash の前に自動探索で載る
        assert keys.index("smcc") < keys.index("jcb") < keys.index("paypay") < keys.index("cash")

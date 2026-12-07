from teave import recognize_pii


def test_historical_exchange_requires_a_phone_label():
    text="📞 telefonil: Västerås 35508, vrd Västerås 44404."
    hits=[span for span in recognize_pii(text,"et") if span.label=="PHONE_NUMBER"]
    assert [(text[s.start:s.end],s.validation) for s in hits]==[("35508","labelled-local-exchange")]

from teave import recognize_datetimes


def test_next_ordinal_is_not_a_two_digit_year():
    text = "ehk 30. novembriks, 31. märtsiks või 31.\njuuliks)."
    dates = recognize_datetimes(text, "et")
    assert [(d.normalized, text[d.start:d.end]) for d in dates] == [
        ("--11-30", "30. novembriks"),
        ("--03-31", "31. märtsiks"),
        ("--07-31", "31.\njuuliks"),
    ]

import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(('language', 'source', 'first', 'last', 'time'), [
    ('ru', 'в 1970–1980-х годах', '1970', '1989', None),
    ('ru', 'которая в 1960–1970-х годах устраивала', '1960', '1979', None),
    ('ru', 'в течение четырех лет, с 1983-го по 1987 год, жила под чужим', '1983', '1987', None),
    ('ru', '30 ноября 1989 года в 8.30 утра глава', '1989-11-30', None, '08:30'),
    ('ru', '30 ноября 1989 года в 8.30.', '1989-11-30', None, '08:30'),
    ('et', '14.—18. nowembri', '--11-14', '--11-18', None),
    ('et', 'Kui 28.\nnowembriks mõnes', '--11-28', None, None),
    ('et', 'Kinnitatud 26. nomembril 1918.\nI.', '1918-11-26', None, None),
    ('et', 'walis 27. nomembril s. a. tagasiastunud', '--11-27', None, None),
    ('et', 'Pärast 1917. a. 24. oktobrit wäljaantud', '1917-10-24', None, None),
    ('et', 'piirkonda, 26. no-\niwemibrist 1918. a.,', '1918-11-26', None, None),
    ('et', 'piirkonda, 26. noiwemibrist 1918. a.,', '1918-11-26', None, None),
    ('et', 'seks, 25. nomembrist 1918. a. arwates', '1918-11-25', None, None),
])
def test_archival_ocr_date_offsets(language, source, first, last, time):
    span, = recognize_datetimes(source, language)
    assert (span.normalized, span.range_end, span.time) == (first, last, time)
    assert span.text == source[span.start:span.end]


def test_dotted_slash_uses_verified_calendar_offset_not_a_date_range():
    source = '15./28. nowembril\n1917'
    row, = recognize_datetimes(source, 'et')
    assert row.text == source
    assert (row.normalized, row.range_end, row.calendar) == ('1917-11-28', None, 'dual_old_new')
    assert row.alternatives == ('1917-11-15', '1917-11-28')
    other = recognize_datetimes('14./28. nowembril 1917', 'et')
    assert {d.normalized for d in other} == {'1917-11-14', '1917-11-28'}
    assert not any(d.calendar == 'dual_old_new' for d in other)


def test_russian_connector_and_clock_require_calendar_context():
    assert not recognize_datetimes('с 1983 по 1987 страниц', 'ru')
    row, = recognize_datetimes('30 ноября 1989 года в 8 районах', 'ru')
    assert row.time is None


def test_masking_recognises_an_ocr_split_month_without_masking_year_labels():
    from teave.browser import date_month_mask_ranges
    row, = recognize_datetimes('26. no-\niwemibrist 1918. a.', 'et')
    assert [row.text[start:end] for start, end in date_month_mask_ranges(row, 'et')] == ['no-\niwemibrist']

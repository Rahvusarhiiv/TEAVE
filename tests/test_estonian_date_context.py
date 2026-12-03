import pytest

from teave import recognize_datetimes
from teave._ner import EntitySpan


@pytest.mark.parametrize(('text', 'expected'), [
    ('Mainoris aasta-\ntel 1986 kuni 1991 ning', [('1986', '1991', None)]),
    ('Töötas aastatel 1986 kuni 1991.', [('1986', '1991', None)]),
    ('(18.–22. detsember 1839)', [('1839-12-18', '1839-12-22', None)]),
    ('19., 21. ja 26. oktoober.', [('--10-19', None, None), ('--10-21', None, None), ('--10-26', None, None)]),
    ('kontserdid (27. ja 29. aprillil, 2., 4., 9., 12. ja 16. mail) möödusid',
     [(f'--{day}', None, None) for day in ('04-27', '04-29', '05-02', '05-04', '05-09', '05-12', '05-16')]),
    ('1827\n\n26. märts. Õhtul kell kolmveerand 6 lõpeb', [('1827-03-26', None, '17:45')]),
    ('1827\n\n\n26. märts. Õhtul kell kolmveerand 6 lõpeb', [('1827-03-26', None, '17:45')]),
    ('7. juulil 2024 hommikul kell pool 8', [('2024-07-07', None, '07:30')]),
    ('7. juulil 2024 hommikul kell pool 12', [('2024-07-07', None, '11:30')]),
    ('7. juulil 2024 õhtul kell pool 12', [('2024-07-07', None, '23:30')]),
    ('psalmid, 17.–18. sajandi vabadusvõitlejate', [('1601', '1800', None)]),
    ('edu 19. sajandi algul.', [('1801', '1900', None)]),
    ('Dokument nr 1827\n\n26. märts.', [('--03-26', None, None)]),
    ('19. sajandi algul eKr', []),
    ('Kogused olid 18 kuni 22 ja 1900 kuni 1950 liitrit.', []),
])
def test_calendar_context(text, expected):
    rows = recognize_datetimes(text, 'et')
    assert [(d.normalized, d.range_end, d.time) for d in rows] == expected
    assert all(d.text == text[d.start:d.end] for d in rows)
    assert all(left.end <= right.start for left, right in zip(rows, rows[1:]))


@pytest.mark.parametrize('suffix', ['’ga ', "'le ", ' '])
def test_lifespan_after_person_retains_offsets_with_suffix(suffix):
    name = 'Marie D’Agoult'
    text = f'📖 {name}{suffix}(1805–1876)'
    start = text.index(name)
    entity = EntitySpan(start=start, end=start+len(name), label='PERSON', score=.99, raw_label='PER')
    assert recognize_datetimes(text, 'et') == ()
    date, = recognize_datetimes(text, 'et', entities=[entity])
    assert (date.normalized, date.range_end, date.event_category) == ('1805', '1876', 'Life span')
    assert text[date.start:date.end] == date.text == '1805–1876'


def test_lifespan_not_attached_across_other_words():
    text = 'Marie D’Agoult ja teine isik (1805–1876)'
    entity = EntitySpan(start=0, end=len('Marie D’Agoult'), label='PERSON', score=.99, raw_label='PER')
    assert recognize_datetimes(text, 'et', entities=[entity]) == ()

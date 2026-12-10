import pytest

from teave import EntitySpan, combine_address_spans, decode_isbn, isbn13, recognize_datetimes
from teave._dates.masking import date_month_mask_ranges
from teave._preprocess import join_wrapped_lines
from teave._roster import repair_roster_names


@pytest.mark.parametrize(('text','value','end'),[
    ('24 09.1993','1993-09-24',None),('01.? 1995','1995',None),
    ('1937 kevadel','1937-03','1937-05'),('1936 sügissemestril','1936-09','1936-12'),
    ('1939 kevadsemestril','1939-01','1939-06'),
    ('aprilli esimesel nädalal','--04-01','--04-07'),
    ('1820-ndail aastail','1820','1829'),('aastatel 1994–95','1994','1995'),
    ('1997. aasta juunis-juulis','1997-06','1997-07'),
    ('1998. aasta esimese poole','1998-01','1998-06'),
    ('1959/60. õppeaasta sügisel','1959-09','1959-11'),
    ('1996. aasta juuni algul','1996-06-01','1996-06-10'),
])
def test_stated_windows(text,value,end):
    row,=recognize_datetimes(text,'et')
    assert (row.text,row.normalized,row.range_end)==(text,value,end)


def test_calendar_context_and_editorial_today():
    rows=recognize_datetimes('1963. a soovitati juubelit mitte tähistada. Olin 8. juunil Moskvas. Nagu täna teame.','et')
    assert [(r.normalized,r.pattern) for r in rows][-1]==('täna','relative-unresolved')
    assert rows[-2].normalized=='1963-06-08'
    assert recognize_datetimes('31. mail / 1. juunil 1958','et')[0].normalized=='1958-05-31'
    date,=recognize_datetimes('reede õhtul','et')
    assert (date.weekday,date.time,date.time_end)==(4,'18:00','23:59')
    date,=recognize_datetimes('1996. aasta juuni algul','et')
    assert {date.text[a:b] for a,b in date_month_mask_ranges(date,'et')}=={'juuni','algul'}


def test_roster_repairs_predictions_that_cross_a_printed_row():
    source='Aadamsoo, Arno\n\nAaviksoo, Jaak\nAid, Ahto'
    first=source.index('Arno');second=source.index('Jaak')
    raw=[EntitySpan(0,8,'PERSON',.9,'PER'),EntitySpan(first,first+len('Arno\n\nAaviksoo'),'PERSON',.9,'PER'),
         EntitySpan(second,second+len('Jaak\nAid'),'PERSON',.9,'PER')]
    rows=repair_roster_names(source,raw)
    assert [source[r.start:r.end] for r in rows]==['Aadamsoo, Arno','Aaviksoo, Jaak','Aid, Ahto']
    assert '\nAid' in join_wrapped_lines(source).text


def test_inline_floor_and_comparison_preserve_surface():
    source='kell 16 Puusepa 6 II korruse koosolek. Puusepa 8 ja Puusepa 1a vahel.'
    import re
    places=[EntitySpan(*m.span(),'LOCATION',.9,'LOC') for m in re.finditer('Puusepa',source)]
    rows=combine_address_spans(source,places)
    assert [(source[p.start:p.end],p.canonical_text) for p in rows]==[
        ('Puusepa 6 II','Puusepa 6'),('Puusepa 8','Puusepa 8'),('Puusepa 1a','Puusepa 1a')]


def test_isbn_range_data_supplied_by_caller():
    ranges='''<ISBNRangeMessage><EAN.UCCPrefixes><EAN.UCC><Prefix>978</Prefix><Rules>
    <Rule><Range>0000000-1999999</Range><Length>1</Length></Rule></Rules></EAN.UCC></EAN.UCCPrefixes>
    <RegistrationGroups><Group><Prefix>978-0</Prefix><Agency>English language</Agency><Rules>
    <Rule><Range>2000000-6999999</Range><Length>3</Length></Rule></Rules></Group></RegistrationGroups></ISBNRangeMessage>'''
    assert isbn13('0-306-40615-2')=='9780306406157'
    assert isbn13('9780306406158') is None
    parts=decode_isbn('0-306-40615-2',ranges)
    assert (parts.group_name,parts.registrant,parts.publication)==('English language','306','40615')

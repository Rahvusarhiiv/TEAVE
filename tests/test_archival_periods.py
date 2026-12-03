import pytest

from teave import recognize_datetimes


@pytest.mark.parametrize(("language","text","expected"),[
    ("et","15.–30. mai",[("--05-15","--05-30")]),
    ("et","1877 jaanuar-veebruar",[("1877-01","1877-02")]),
    ("et","1876 veebruar",[("1876-02",None)]),
    ("et","ajavahemikul 3. augustist 15. detsembrini 1846 andis",[("1846-08-03","1846-12-15")]),
    ("et","aga 19. või 20. veebruaril. Sel",[("--02-19",None),("--02-20",None)]),
    ("et","Ajaleheuudis 1800-ndate aastate algusest:",[("1800","1804")]),
    ("fi","saawuin Heinäkuun 12\npäiwä.",[("--07-12",None)]),
    ("fi","Joulukuun 28 päiwä 1882",[("1882-12-28",None)]),
    ("fi","Vuosi. 1911 alkoi",[("1911",None)]),
    ("fi","kun lokakuun lopulla 1911",[("1911-10",None)]),
    ("fi","Talvi 1892\noli",[("1892",None)]),
    ("fi","1890-luvulla",[("1890","1899")]),
    ("fi","1880-luvun\nalkupuolella",[("1880","1884")]),
    ("fi","V. 1892",[("1892",None)]),
    ("fi","1880-luvulla ja aikaisemminkin",[("1880","1889")]),
    ("fi","Kesällä vuonna 1665",[("1665-06","1665-08")]),
    ("fi","Myöhään syksyllä, 1912",[("1912-09","1912-11")]),
])
def test_archival_periods(language,text,expected):
    results=recognize_datetimes(text,language)
    assert [(span.normalized,span.range_end) for span in results]==expected
    assert all(text[span.start:span.end]==span.text for span in results)
    if "või" in text:
        assert all("Alternative days" in span.temporal_note for span in results)

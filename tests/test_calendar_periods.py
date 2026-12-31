import asyncio
import json
from dataclasses import asdict

import pytest

from teave import EntitySpan, recognize_datetimes
from teave.browser import BrowserAnalyzer


@pytest.mark.parametrize("text,start,end", [
    ("aastal 58 042 e. m. a.", "-58042", None),
    ("aastal 33\u00a0848 e. m. a.", "-33848", None),
    ("XIX sajandil", "1801", "1900"),
    ("XXI sajandi algul", "2001", "2100"),
    ("XX sajandi keskel", "1901", "2000"),
    ("XIX sajandi teisest poolest", "1851", "1900"),
    ("14. sajandisse", "1301", "1400"),
    ("sügis 2003", "2003-09", "2003-11"),
])
def test_periods(text,start,end):
    row, = recognize_datetimes(text, "et")
    assert (row.text,row.normalized,row.range_end)==(text,start,end)


def test_not_years():
    assert not recognize_datetimes("Vanus umbes 1000 aastat, 2000 aasta vanust. IIII sajandil.", "et")


@pytest.mark.parametrize("space", [" ", "\u00a0", "\u202f", "\u2009"])
def test_typeset_years_after_entities(space):
    text = ("📖 Ralph E. Gomory 2005. aastal ilmunud. Apple’i 1997. aasta kuulsas "
            "reklaamikampaanias. Ainuüksi 2007. aastal aga oli 1990. aastaiks elu-töö.").replace(" ", space)

    async def infer(request):
        start = text.index("Ralph")
        return json.dumps({"dtype":"fp32", "device":"wasm", "entities":[
            asdict(EntitySpan(start, start+len("Ralph E. Gomory"), "PERSON", .9, "B-PER"))]})

    dates = recognize_datetimes(text, "et")
    assert [d.normalized for d in dates] == ["2005","1997","2007","1990"]
    assert all(text[d.start:d.end] == d.text for d in dates)
    assert asyncio.run(BrowserAnalyzer(infer).analyze(text, "et")).analysis.dates == dates


def test_browser_and_python_parity():
    text = ("(sügis 2004 ja kevad 2005). Kirjastajale 1. juunil 2012. "
            "Kavandama 2008. aasta suvel ja uurima 2008. aastal. Tema 1997. aastal aset. "
            "Ettepanekuid. 1997. aasta MacWorld. Dickensi 1943. aastal ilmunud. "
            "Apple’i 1997. aasta kuulsas. Alles 1980. aastate keskel, oli 1990. aastaiks elu-töö.")
    dates=recognize_datetimes(text,"et")
    assert [r.normalized for r in dates]==["2004-09","2005-03","2012-06-01","2008-06","2008",
                                           "1997","1997","1943","1997","1984","1990"]
    result=asyncio.run(BrowserAnalyzer().analyze(text,"et",tasks=("datetime",)))
    assert result.analysis.dates==dates

import pytest

from teave._dates.events import classify_date_cue
from teave._dates.schemas import DateSpan


LANGUAGES = ("et", "fi", "lv", "ru")
DATES = (
    "6. detsembril 1920",
    "6. joulukuuta 1920",
    "1920. gada 6. decembrī",
    "6 декабря 1920 года",
)


def _localized(cases):
    return [
        pytest.param(label, text.format(date=date), date, id=f"{label}-{language}")
        for label, *translations in cases
        for language, date, text in zip(LANGUAGES, DATES, translations, strict=True)
    ]


def _cue(text, date):
    start = text.index(date)
    return classify_date_cue(
        text, DateSpan(date, "1920-12-06", "day", start, start + len(date), "test")
    )


@pytest.mark.parametrize(
    "label,text,date",
    _localized(
        [
            ("Birth", "Sündis {date}.", "Syntyi {date}.", "Dzima {date}.", "Родился {date}."),
            ("Birth", "Selts asutati {date}.", "Seura perustettiin {date}.",
             "Biedrība dibināta {date}.", "Общество основано {date}."),
            ("Death or burial", "Suri {date}.", "Kuoli {date}.", "Mira {date}.", "Умер {date}."),
            ("Marriage", "Abiellus {date}.", "Avioitui {date}.", "Apprecējās {date}.", "Женился {date}."),
            ("Baptism", "Ristiti {date}.", "Kastettiin {date}.",
             "Kristīts {date}.", "Крещён {date}."),
            ("Education", "Õppis {date}.", "Opiskeli {date}.",
             "Studēja {date}.", "Учился {date}."),
            ("Service or work", "Töötas {date}.", "Työskenteli {date}.",
             "Strādāja {date}.", "Работал {date}."),
            ("Photo", "Pildistatud {date}.", "Kuvattu {date}.",
             "Foto: {date}.", "Фото: {date}."),
            ("Transaction", "Osteti {date}.", "Ostettiin {date}.",
             "Nopirka {date}.", "Купил {date}."),
            ("Construction", "Ehitati {date}.", "Rakennettiin {date}.",
             "Uzcēla {date}.", "Построили {date}."),
            ("Legal or government decision", "Otsus tehti {date}.", "Päätös tehtiin {date}.",
             "Lēmums pieņemts {date}.", "Уголовное дело возбуждено {date}."),
            ("Conflict", "Rünnak algas: sissetung toimus {date}.", "Hyökkäys alkoi {date}.",
             "Iebrukums sākās {date}.", "Вторжение началось {date}."),
            ("Media or public presentation", "Trükitud {date}.", "Painettu {date}.",
             "Iespiests {date}.", "Напечатано {date}."),
            ("Event", "Koosolekul {date}.", "Kokouksessa {date}.",
             "Sapulcē {date}.", "{date}. Состоялось собрание."),
            ("Congress or conference", "Kongress toimus {date}.", "Kongressi pidettiin {date}.",
             "Kongress notika {date}.", "Конгресс состоялся {date}."),
            ("Incident", "Sõimas teda {date}.", "Haukkui häntä {date}.",
             "Apvainoja viņu {date}.", "Оскорбил его {date}."),
            ("Travel", "Saabusin {date}.", "Saapui {date}.", "Ieradās {date}.", "Прибыл {date}."),
            ("Correspondence", "Saadetud {date}.", "Lähetetty {date}.",
             "Nosūtīts {date}.", "Отправлено {date}."),
            ("Document or signature", "Allkirjastatud {date}.", "Allekirjoitettu {date}.",
             "Parakstīts {date}.", "Подписано {date}."),
            ("Birth", "Sündimise aeg ning koht.\n{date}", "Syntymäaika ja -paikka.\n{date}",
             "Dzimšanas datums un vieta.\n{date}", "Дата и место рождения.\n{date}"),
            ("Legal or government decision", "Kohtuistungi protokoll.\n{date}",
             "Oikeuden istunnon pöytäkirja.\n{date}", "Tiesas sēdes protokols.\n{date}",
             "Протокол судебного заседания.\n{date}"),
            ("Birth", "Sünnitunnistus.\n{date} poeglaps Jaan. Isa: Jüri.",
             "Syntymä- ja kastetodistus.\n{date} poikalapsi Juho. Isä: Jussi.",
             "Dzimšanas apliecība.\n{date} zēns Jānis. Tēvs: Juris.",
             "Свидетельство о рождении.\n{date} мальчик Иван. Отец: Юрий."),
            ("Birth", "Mari, snd. {date}.", "Maija, s. {date}.",
             "Marija, dz. {date}.", "Мария, р. {date}."),
            ("Death or burial", "Mari, sünd. Saar, suri {date}.", "Maija, s. Saari, kuoli {date}.",
             "Marija, dz. Liepa, mira {date}.", "Мария, р. Липова, умерла {date}."),
            (None, "Mari, sünd. Saar, {date}.", "Maija, s. Saari, {date}.",
             "Marija, dz. Liepa, {date}.", "Мария, р. Липова, {date}."),
            (None, "Otsus saadeti. Veel üks lause {date}.",
             "Päätös tehtiin. Toinen lause {date}.", "Lēmums pieņemts. Vēl viens teikums {date}.",
             "Документ готов. Ещё одно предложение {date}."),
        ]
    ),
)
def test_shared_date_event_rules(label, text, date):
    cue = _cue(text, date)
    assert (cue.label if cue else None) == label

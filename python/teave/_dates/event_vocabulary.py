"""Localized cues and clause grammar for the shared date-event classifier.

Each event uses the same matching and scoring rules across all four document
languages. Phrases can coexist in one document, so compile a union of their
cues rather than making document-language detection a prerequisite.
"""

# In priority order for equally close cues. Founding and personal birth share
# the published category but use separate cue groups.
EVENT_CUES = (
    ("Birth", "🎂", {
        "et": r"loodi|asutatud|asutati|asutamine|moodustati",
        "fi": r"perustett\w*",
        "lv": r"dibināt\w*|izveidot\w*",
        "ru": r"основан\w*|учрежд[её]н\w*|создан\w*",
    }),
    ("Photo", "📷", {
        "et": r"foto|fotol|fotod|pildistatud",
        "fi": r"valokuv\w*|kuvattu",
        "lv": r"fotogrāf\w*|fotograf\w*|foto",
        "ru": r"фотограф\w*|фото|снимок|снимк\w*",
    }),
    ("Transaction", "💱", {
        "et": r"ostu\w*|ostis|osteti|müüma|müüs|müüdi|tasus",
        "fi": r"osti|ostett\w*|ostami\w*|myi|myyty|myym\w*|maksoi|kauppa",
        "lv": r"pirk\w*|nopirk\w*|pārd\w*|samaks\w*|darījum\w*",
        "ru": r"купил\w*|покуп\w*|продал\w*|продаж\w*|заплатил\w*|оплатил\w*|сделк\w*",
    }),
    ("Construction", "🏗️", {
        "et": r"ehitada|ehitati|ehitami\w*",
        "fi": r"rakennett\w*|rakennus\w*|rakent\w*",
        "lv": r"būvniec\w*|uzcelt\w*|uzcēl\w*|celtniec\w*",
        "ru": r"строительств\w*|постро\w*|возвед\w*",
    }),
    ("Death or burial", "🕯️", {
        "et": r"suri|surid|surnud|surm\w*|surem\w*|matmis\w*|maetud",
        "fi": r"kuoli\w*|kuoll\w*|kuolem\w*|haudat\w*|hautaus\w*",
        "lv": r"miris\w*|mirusi|mira|nāv\w*|apbed\w*",
        "ru": r"умер\w*|смерт\w*|м[её]ртв\w*|погиб\w*|похорон\w*|погреб[её]н\w*",
    }),
    ("Marriage", "💍", {
        "et": r"abiellu\w*|abielu\w*",
        "fi": r"avioit\w*|avioliit\w*|vihit\w*|naimis\w*",
        "lv": r"laulīb\w*|laulāt\w*|precēj\w*|apprec\w*|prec\w*",
        "ru": r"женил\w*|женитьб\w*|замуж\w*|свадьб\w*|брак(?:а|е|ом)?",
        "en": r"marri\w*",
    }),
    ("Legal or government decision", "⚖️", {
        "et": (
            r"kohtuistumis\w*|kohtuistung\w*|rahukohtuniku\w*|istung\w*|kohus|kohtu\w*|otsus\w*|kaebus\w*|"
            r"valitsuse\w*|volikogu\w*|kohtuniku\w*|ministri\w*|ministeeriumi\w*|komitee\w*|määrus\w*|seadus\w*|"
            r"eelnõu\w*|akt(?:i|is|ist|iga)?"
        ),
        "fi": (
            r"oikeuden|oikeudenkäyn\w*|tuomio\w*|tuomitt\w*|laki|lakia|lain|lakiehdot\w*|asetus\w*|päätös\w*|"
            r"päätöks\w*|istunto\w*|hallituk\w*|valtuusto\w*|ministeri\w*|komitea\w*|valitus\w*"
        ),
        "lv": (
            r"tiesas\s+sēd(?:es|ē)|tiesas|tiesā|tiesved\w*|spriedum\w*|likum\w*|lēmum\w*|"
            r"kriminālliet\w*|sūdzīb\w*|ministr\w*|komitej\w*|valdīb\w*"
        ),
        "ru": (
            r"судебн\w*\s+заседани\w*|уголовн\w*\s+дел\w*|суд(?:а|е|ом|у|ебн\w*)?|закон\w*|законопроект\w*|"
            r"постановлен\w*|приговор\w*|указ(?:а|ом|е)?|заседани\w*|правительств\w*|министерств\w*|министр\w*|"
            r"комитет\w*|жалоб\w*"
        ),
    }),
    ("Education", "🎓", {
        "et": r"õppi\w*|õpetab|gümna\w*|kool\w*",
        "fi": r"opisk\w*|opetti|opetta\w*|koulu\w*|yliopisto\w*|valmistui|todistus\w*",
        "lv": r"mācīj\w*|mācīb\w*|studēj\w*|skol\w*|universitāt\w*|absolv\w*",
        "ru": r"учил\w*|обуч\w*|препода\w*|окончил\w*|школ\w*|университет\w*|гимнази\w*|образован\w*",
        "en": r"stud\w*",
    }),
    ("Service or work", "🧰", {
        "et": r"teeni(?:nud|s|stus)\w*|tööta\w*|ametis\w*|parteis|meistritöö\w*|karjäär\w*",
        "fi": r"palvel\w*|työskent\w*|työsken\w*|työssä|virkaan|mestarityö\w*|ura(?:lla|n)?",
        "lv": r"strādā\w*|dienest\w*|karjer\w*|amatā|meistardarb\w*",
        "ru": r"работа\w*|служил\w*|служб\w*|карьер\w*|должност\w*|назначен\w*",
    }),
    ("Conflict", "⚔️", {
        "et": (
            r"landesv(?:ä|ää|e)r\w*|lahing\w*|sõja\w*|riigipöörde\w*|purustati|vabastati|sõtta|küüditami\w*|"
            r"pommitami\w*|annekteeris|sissetung\w*"
        ),
        "fi": (
            r"sota|sotaan|sodan|sodassa|taistel\w*|hyökkä\w*|pommit\w*|kyydity\w*|karkot\w*|vallankumou\w*|"
            r"terror\w*|miehity\w*"
        ),
        "lv": r"karš|kara|karā|kauj\w*|iebruk\w*|anekt\w*|bombard\w*|deport\w*|teror\w*|atbrīvo\w*",
        "ru": (
            r"войн\w*|военн\w*|вторжен\w*|аннекс\w*|депортац\w*|бомбард\w*|переворот\w*|теракт\w*|террорист\w*|"
            r"битв\w*|разгром\w*|освобожд\w*"
        ),
    }),
    ("Media or public presentation", "📰", {
        "et": r"arvustus\w*|ettekanne\w*|eessõna\w*|trükitud|ilmunud|kirjeldanud|ajalehes",
        "fi": r"julkaist\w*|julkais\w*|esipuhe\w*|painett\w*|sanomalehd\w*|arvostel\w*|esitelm\w*",
        "lv": r"publicē\w*|izdot\w*|priekšvārd\w*|iespiest\w*|laikrakst\w*|recenz\w*|referāt\w*",
        "ru": r"опубликов\w*|публикац\w*|предислов\w*|напечат\w*|газет\w*|реценз\w*|доклад\w*|описал\w*",
    }),
    ("Event", "🗓️", {
        "et": r"koosolekul|näitemäng\w*",
        "fi": r"kokou\w*|näytel\w*|tapahtum\w*",
        "lv": r"sapulc\w*|izrād\w*|pasākum\w*",
        "ru": r"собрани\w*|совещани\w*|спектакл\w*|мероприяти\w*",
    }),
    ("Congress or conference", "🗣️", {
        "et": r"kongress\w*|konverents\w*",
        "fi": r"kongress\w*|konferens\w*",
        "lv": r"kongres\w*|konferenc\w*",
        "ru": r"конгресс\w*|конференц\w*|съезд\w*",
        "en": r"congress\w*|conference\w*",
    }),
    ("Incident", "⚠️", {
        "et": r"sõimas\w*|jõllitate\w*",
        "fi": r"solvas\w*|haukkui|tuijott\w*|välikohtau\w*",
        "lv": r"apvainoj\w*|lamāj\w*|incident\w*",
        "ru": r"оскорб\w*|ругал\w*|инцидент\w*",
    }),
    ("Travel", "🧳", {
        "et": r"tulime|lahkusin|saabusin|sõitsin|reisisin|külastada|viibisin",
        "fi": r"matkust\w*|saapui|lähti|vierail\w*|oleskel\w*|muutti",
        "lv": r"ceļoj\w*|ierad\w*|aizbrauc\w*|apmeklēj\w*|uzturēj\w*",
        "ru": r"приех\w*|уех\w*|переех\w*|отправил\w*|прибыл\w*|покинул\w*|посетил\w*|путешеств\w*",
    }),
    ("Correspondence", "✉️", {
        "et": r"lugupidamisega|austusega|vastus\w*|saadud|saadetud|kirjast|[^\W\d_]{0,24}kiri",
        "fi": r"kirje\w*|vastaanotett\w*|lähetett\w*|terveisin|kunnioittavasti",
        "lv": r"vēstul\w*|nosūtīt\w*|saņemt\w*|ar\s+cieņu",
        "ru": r"письм\w*|переписк\w*|телеграмм\w*|с\s+уважением|получено|отправлено",
    }),
    ("Document or signature", "✍️", {
        "et": r"nimel|allkirj\w*|koolijuhataja\w*",
        "fi": r"allekirjoit\w*|asiakirj\w*|jäljennös",
        "lv": r"parakst\w*|dokument\w*|norakst\w*",
        "ru": r"подпис\w*|документ\w*|копия",
    }),
    ("Baptism", "🕊️", {
        "et": r"ristiti|ristim\w*",
        "fi": r"kastett\w*|kastoi|kaste\w*",
        "lv": r"kristīt\w*|kristīb\w*|kristit\w*",
        "ru": r"крещ\w*|крестил\w*",
    }),
    ("Birth", "🎂", {
        "et": r"sünd\w*|sünni\w*|snd|sd|süd",
        "fi": r"synt\w*|s(?=\.)",
        "lv": r"dzim\w*|dz(?=\.)",
        "ru": r"родил\w*|рожд\w*|р(?=\.)",
        "en": r"born",
    }),
)

# Only a recognized whole heading can own a date across its final full stop.
DATE_FIELD_HEADINGS = {
    "Birth": {
        "et": r"(?:sündimise\s+aeg|sünni\s*aeg)\s+(?:ning|ja)\s+-?\s*koht",
        "fi": r"syntymäaika\s+ja\s+-?(?:syntymä)?paikka",
        "lv": r"dzimšanas\s+(?:laiks|datums)\s+un\s+vieta",
        "ru": r"(?:дата|время)\s+и\s+место\s+рождения",
    },
    "Legal or government decision": {
        "et": r"kohtuistu(?:ngi|mise)\s+protokoll",
        "fi": r"(?:oikeuden\s+)?istunnon\s+pöytäkirja",
        "lv": r"tiesas\s+sēdes\s+protokols",
        "ru": r"протокол\s+судебного\s+заседания|судебный\s+протокол",
    },
}

# Short natal forms can also be followed by a birth/maiden surname.
NATAL_ABBREVIATIONS = {
    "et": {"sünd", "snd", "sd", "süd"},
    "fi": {"s", "synt"},
    "lv": {"dz", "dzim"},
    "ru": {"р", "род", "рожд"},
}

# Dots in ordinary archival abbreviations do not end a clause.
CLAUSE_ABBREVIATIONS = {
    "et": r"a|jaan|veebr|febr|märts|apr|aug|sept|okt|nov|now|dets|jsk|jaosk|no|nr|ev|lut|kog",
    "fi": r"tammik|helmik|maalisk|huhtik|toukok|kesäk|heinäk|elok|syysk|lokak|marrask|jouluk|nro",
    "lv": r"janv|febr|apr|jūn|jūl|aug|sept|okt|nov|dec|nr|lp",
    "ru": r"г|янв|февр|мар|апр|июн|июл|авг|сент|окт|нояб|дек|д|обл|суд",
}

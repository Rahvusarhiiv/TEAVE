"""Inflected event cues in Finnish, Latvian and Russian.

These supplement the original Estonian cues. A cue is evidence about a local
date phrase, not proof of a biographical fact. Multiword phrases avoid treating
ordinary words such as Russian 'дело' as legal proceedings on their own.
"""
EVENT_CUES = {
    "Birth": (r"synt\w*|perustett\w*|perustettiin", r"dzim\w*|dibināt\w*|izveidot\w*", r"родил\w*|рожд\w*|основан\w*|учрежд[её]н\w*|создан\w*"),
    "Death or burial": (r"kuoli\w*|kuoll\w*|kuolem\w*|haudat\w*|hautaus\w*", r"miris|mirusi|mira|nāve\w*|nāves|apbed\w*", r"умер\w*|смерт\w*|м[её]ртв\w*|погиб\w*|похорон\w*|погреб[её]н\w*"),
    "Marriage": (r"avioit\w*|avioliit\w*|vihit\w*|naimis\w*", r"laulīb\w*|laulāt\w*|precēj\w*|apprec\w*", r"женил\w*|женитьб\w*|замуж\w*|свадьб\w*|брак(?:а|е|ом)?"),
    "Baptism": (r"kastett\w*|kastoi|kaste(?:en|essa)?", r"kristīt\w*|kristīb\w*", r"крещ\w*|крестил\w*"),
    "Legal or government decision": (r"oikeuden|oikeudenkäyn\w*|tuomio\w*|tuomitt\w*|laki|lakia|lain|lakiehdot\w*|asetus\w*|päätös\w*|päätöks\w*|istunto\w*|hallituk\w*|valtuusto\w*|ministeri\w*|komitea\w*|valitus\w*", r"tiesas|tiesā|tiesved\w*|spriedum\w*|likum\w*|lēmum\w*|kriminālliet\w*|sūdzīb\w*|ministr\w*|komitej\w*|valdīb\w*", r"уголовн\w*\s+дел\w*|суд(?:а|е|ом|у|ебн\w*)?|закон\w*|законопроект\w*|постановлен\w*|приговор\w*|указ(?:а|ом|е)?|заседани\w*|правительств\w*|министерств\w*|министр\w*|комитет\w*|жалоб\w*"),
    "Education": (r"opisk\w*|opetti|opetta\w*|koulu\w*|yliopisto\w*|valmistui", r"mācīj\w*|mācīb\w*|studēj\w*|skol\w*|universitāt\w*|absolv\w*", r"учил\w*|обуч\w*|препода\w*|окончил\w*|школ\w*|университет\w*|гимнази\w*"),
    "Service or work": (r"palvel\w*|työskent\w*|työsken\w*|työssä|virkaan|mestarityö\w*|ura(?:lla|n)?", r"strādā\w*|dienest\w*|karjer\w*|amatā|meistardarb\w*", r"работа\w*|служил\w*|служб\w*|карьер\w*|должност\w*|назначен\w*"),
    "Conflict": (r"sota|sotaan|sodan|sodassa|taistel\w*|hyökkä\w*|pommit\w*|kyydity\w*|karkot\w*|vallankumou\w*|terror\w*|miehity\w*", r"karš|kara|karā|kauj\w*|iebruk\w*|anekt\w*|bombard\w*|deport\w*|teror\w*|atbrīvo\w*", r"войн\w*|военн\w*|вторжен\w*|аннекс\w*|депортац\w*|бомбард\w*|переворот\w*|теракт\w*|террорист\w*|битв\w*|разгром\w*|освобожд\w*"),
    "Travel": (r"matkust\w*|saapui|lähti|vierail\w*|oleskel\w*|muutti", r"ceļoj\w*|ierad\w*|aizbrauc\w*|apmeklēj\w*|uzturēj\w*", r"приех\w*|уех\w*|переех\w*|отправил\w*|прибыл\w*|покинул\w*|посетил\w*|путешеств\w*"),
    "Correspondence": (r"kirje\w*|vastaanotett\w*|lähetett\w*|terveisin|kunnioittavasti", r"vēstul\w*|nosūtīt\w*|saņemt\w*|ar\s+cieņu", r"письм\w*|переписк\w*|телеграмм\w*|с\s+уважением|получено|отправлено"),
    "Document or signature": (r"allekirjoit\w*|asiakirj\w*|jäljennös", r"parakst\w*|dokument\w*|norakst\w*", r"подпис\w*|документ\w*|копия"),
    "Photo": (r"valokuv\w*|kuvattu", r"fotogrāf\w*|fotograf\w*|foto", r"фотограф\w*|фото|снимок|снимк\w*"),
    "Transaction": (r"osti|ostett\w*|ostami\w*|myi|myyty|myym\w*|maksoi|kauppa", r"pirk\w*|nopirk\w*|pārd\w*|samaks\w*|darījum\w*", r"купил\w*|покуп\w*|продал\w*|продаж\w*|заплатил\w*|оплатил\w*|сделк\w*"),
    "Construction": (r"rakennett\w*|rakennus\w*|rakent\w*", r"būvniec\w*|uzcelt\w*|uzcēl\w*|celtniec\w*", r"строительств\w*|постро\w*|возвед\w*"),
    "Media or public presentation": (r"julkaist\w*|julkais\w*|esipuhe\w*|painett\w*|sanomalehd\w*|arvostel\w*|esitelm\w*", r"publicē\w*|izdot\w*|priekšvārd\w*|iespiest\w*|laikrakst\w*|recenz\w*|referāt\w*", r"опубликов\w*|публикац\w*|предислов\w*|напечат\w*|газет\w*|реценз\w*|доклад\w*|описал\w*"),
    "Event": (r"kokou\w*|näytel\w*|tapahtum\w*", r"sapulc\w*|izrād\w*|pasākum\w*", r"собрани\w*|совещани\w*|спектакл\w*|мероприяти\w*"),
    "Congress or conference": (r"kongress\w*|konferens\w*", r"kongres\w*|konferenc\w*", r"конгресс\w*|конференц\w*|съезд\w*"),
    "Incident": (r"solvas\w*|haukkui|tuijott\w*|välikohtau\w*", r"apvainoj\w*|lamāj\w*|incident\w*", r"оскорб\w*|ругал\w*|инцидент\w*"),
}

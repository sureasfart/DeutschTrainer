"""Offline practice cards. The example sentences and English cues are written for this app.

Grammar references used for cross-checking:
https://grammis.ids-mannheim.de/VmP-Listen
https://grammis.ids-mannheim.de/kontrastive-grammatik/3645
https://grammis.ids-mannheim.de/progr%40mm/6913
https://www.verbformen.de/konjugation/indikativ/praeteritum/lesen.htm
"""

_PERSONS = ("ich", "du", "er/sie/es", "wir", "ihr", "sie/Sie")
_PERSON_IDS = ("1sg", "2sg", "3sg", "1pl", "2pl", "3pl")
TENSES = ("Präsens", "Präteritum", "Perfekt", "Plusquamperfekt", "Futur I", "Futur II")
_WERDEN = ("werde", "wirst", "wird", "werden", "werdet", "werden")

# Each paradigm lists the six persons in the order above. Bars separate accepted answers.
# Store separable verbs as main-clause forms so the position of their prefix stays visible.
_VERBS = {
    # infinitive: (meaning, present, simple past, perfect auxiliary, past participle)
    "sein": ("to be", "bin, bist, ist, sind, seid, sind",
             "war, warst, war, waren, wart, waren", "sein", "gewesen"),
    "haben": ("to have", "habe, hast, hat, haben, habt, haben",
              "hatte, hattest, hatte, hatten, hattet, hatten", "haben", "gehabt"),
    "machen": ("to make", "mache, machst, macht, machen, macht, machen",
               "machte, machtest, machte, machten, machtet, machten", "haben", "gemacht"),
    "gehen": ("to go on foot", "gehe, gehst, geht, gehen, geht, gehen",
              "ging, gingst, ging, gingen, gingt, gingen", "sein", "gegangen"),
    "kommen": ("to come", "komme, kommst, kommt, kommen, kommt, kommen",
               "kam, kamst, kam, kamen, kamt, kamen", "sein", "gekommen"),
    "bleiben": ("to stay", "bleibe, bleibst, bleibt, bleiben, bleibt, bleiben",
                "blieb, bliebst, blieb, blieben, bliebt, blieben", "sein", "geblieben"),
    "sprechen": ("to speak", "spreche, sprichst, spricht, sprechen, sprecht, sprechen",
                 "sprach, sprachst, sprach, sprachen, spracht, sprachen", "haben", "gesprochen"),
    "nehmen": ("to take", "nehme, nimmst, nimmt, nehmen, nehmt, nehmen",
               "nahm, nahmst, nahm, nahmen, nahmt, nahmen", "haben", "genommen"),
    "geben": ("to give", "gebe, gibst, gibt, geben, gebt, geben",
              "gab, gabst, gab, gaben, gabt, gaben", "haben", "gegeben"),
    "sehen": ("to see", "sehe, siehst, sieht, sehen, seht, sehen",
              "sah, sahst, sah, sahen, saht, sahen", "haben", "gesehen"),
    "lesen": ("to read", "lese, liest, liest, lesen, lest, lesen",
              "las, lasest|last, las, lasen, last|laset, lasen", "haben", "gelesen"),
    "anrufen": ("to call on the telephone",
                "rufe an, rufst an, ruft an, rufen an, ruft an, rufen an",
                "rief an, riefst an, rief an, riefen an, rieft an, riefen an", "haben", "angerufen"),
}

def build_verb_tables(verbs):
    cards = []
    features = {}
    irregular = []
    for lemma, (english, present, past, auxiliary, participle) in verbs.items():
        present_forms = present.split(", ")
        past_forms = past.split(", ")
        auxiliaries = auxiliary.split("|")
        participles = participle.split("|")

        def compound_forms(tense_index):
            series = [_VERBS[aux][tense_index].split(", ") for aux in auxiliaries]
            return ["|".join(f"{form} {part}" for form in forms for part in participles)
                    for forms in zip(*series, strict=True)]

        perfect_forms = compound_forms(1)
        for tense, tense_id, description, forms in (
            ("Präsens", "pres", "现在时", present_forms),
            ("Präteritum", "past", "过去时", past_forms),
            ("Perfekt", "perf", "现在完成时", perfect_forms),
            ("Plusquamperfekt", "plup", "过去完成时", compound_forms(2)),
            ("Futur I", "fut1", "第一将来时", [f"{aux} {lemma}" for aux in _WERDEN]),
            ("Futur II", "fut2", "第二将来时",
             ["|".join(f"{form} {part} {aux}" for aux in auxiliaries for part in participles)
              for form in _WERDEN]),
        ):
            for person, person_id, form in zip(_PERSONS, _PERSON_IDS, forms, strict=True):
                card_id = f"verb:{lemma}:{tense_id}:{person_id}"
                prompt = (f"{person} · {description}（{tense}） · 动词原形以 {lemma[0]} 开头。\n"
                          "按陈述句语序写动词部分，省略主语。")
                cards.append((card_id, "verb", english, lemma, prompt, form))
                features[card_id] = (tense, person)
        if lemma != "machen":
            irregular.append((lemma, english, present_forms[2], past_forms[2], perfect_forms[2]))
    return cards, features, irregular


_VERB_CARDS, VERB_FEATURES, _IRREGULAR_REFERENCE = build_verb_tables(_VERBS)

# A gloss gives the intended sense whenever a verb can take several prepositions.
# Entries contain: stable ID, English cue, dictionary form, sentence, missing preposition.
_PREPOSITIONS = (
    ("with-a-key", "with a key (using a tool)", "mit + Dat.",
     "Lena öffnet die Tür ___ einem Schlüssel.", "mit"),
    ("without-a-ticket", "without a ticket", "ohne + Akk.",
     "Er steigt ___ einen Fahrschein in den Bus.", "ohne"),
    ("since-april", "since April", "seit + Dat.",
     "Wir wohnen ___ April in Bremen und sind noch heute hier.", "seit"),
    ("through-a-tunnel", "through the tunnel", "durch + Akk.",
     "Der Zug fährt ___ den langen Tunnel.", "durch"),
    ("in-library", "in the library (location)", "in + Dat.",
     "Die Bücher stehen ___ der Bibliothek.", "in"),
    ("into-library", "into the library (destination)", "in + Akk.",
     "Die Studentin geht ___ die Bibliothek hinein.", "in"),
    ("wait-for", "to wait for", "warten auf + Akk.", "Lea wartet ___ ihren Bruder.", "auf"),
    ("interested-in", "to be interested in", "sich interessieren für + Akk.",
     "Ich interessiere mich ___ moderne Kunst.", "für"),
    ("care-for", "to look after", "sich kümmern um + Akk.", "Wer kümmert sich ___ den Hund?", "um"),
    ("participate-in", "to take part in", "teilnehmen an + Dat.",
     "Ali nimmt ___ einem Wettbewerb teil.", "an"),
    ("depend-on", "to depend on", "abhängen von + Dat.", "Unser Plan hängt ___ dem Wetter ab.", "von"),
    ("ask-for", "to ask someone for something", "jemanden um etwas bitten",
     "Mira bittet ihren Onkel ___ Rat.", "um"),
    ("thank-for", "to give thanks for something", "sich bedanken für + Akk.",
     "Paul bedankt sich bei Sara ___ ihre Hilfe.", "für"),
    ("thank-person", "to thank someone", "sich bedanken bei + Dat.",
     "Paul bedankt sich ___ seiner Nachbarin für die Hilfe.", "bei"),
    ("consist-of", "to consist of", "bestehen aus + Dat.",
     "Der Kurs besteht ___ drei Teilen.", "aus"),
    ("prepare-for", "to prepare for", "sich vorbereiten auf + Akk.",
     "Wir bereiten uns ___ die Prüfung vor.", "auf"),
    ("speak-with", "to speak with someone", "sprechen mit + Dat.",
     "Ich spreche ___ meiner Lehrerin über den Kurs.", "mit"),
    ("speak-about", "to talk about something", "sprechen über + Akk.",
     "Ich spreche mit Lena ___ den neuen Plan.", "über"),
    ("dream-of", "to dream of", "träumen von + Dat.", "Er träumt ___ einer Reise nach Wien.", "von"),
    ("congratulate-on", "to congratulate someone on something", "jemandem zu etwas gratulieren",
     "Wir gratulieren dir ___ deiner bestandenen Prüfung.", "zu"),
    ("decide-for", "to opt for", "sich entscheiden für + Akk.",
     "Ich entscheide mich ___ den früheren Zug.", "für"),
    ("look-forward", "to look forward to", "sich freuen auf + Akk.",
     "Du kommst erst nächste Woche. Ich freue mich schon ___ deinen Besuch.", "auf"),
    ("pleased-about", "to be pleased about", "sich freuen über + Akk.",
     "Danke für das Foto! Ich habe mich sehr ___ dein Geschenk gefreut.", "über"),
    ("ask-about", "to ask about", "fragen nach + Dat.",
     "Der Gast fragt die Fahrerin ___ dem Weg zum Bahnhof.", "nach"),
    ("remember", "to remember", "sich erinnern an + Akk.",
     "Lena erinnert sich gut ___ ihren ersten Schultag.", "an"),
    ("think-about", "to think about", "nachdenken über + Akk.",
     "Wir denken noch ___ deinen Vorschlag nach.", "über"),
)

# The English cue and sentence prefix constrain which expression is being recalled.
_PHRASES = (
    ("decision", "to make a decision", "eine Entscheidung treffen",
     "Wir müssen heute eine Entscheidung ___.", "treffen"),
    ("question", "to ask a question", "eine Frage stellen",
     "Darf ich Ihnen eine Frage ___?", "stellen"),
    ("attention", "to pay attention to someone", "jemandem Aufmerksamkeit schenken",
     "Wir sollten dem Kind mehr Aufmerksamkeit ___.", "schenken"),
    ("farewell", "to say farewell", "Abschied nehmen",
     "Am letzten Tag mussten wir Abschied ___.", "nehmen"),
    ("role", "to play a role", "eine Rolle spielen",
     "Die Entfernung kann bei der Wahl der Schule eine Rolle ___.", "spielen"),
    ("appointment", "to arrange an appointment", "einen Termin vereinbaren",
     "Ich möchte einen Termin mit Frau Koch ___.", "vereinbaren"),
    ("promise", "to keep a promise", "ein Versprechen halten",
     "Du solltest dein Versprechen ___.", "halten|einhalten|einlösen"),
    ("mistake", "to make a mistake", "einen Fehler machen",
     "Auch erfahrene Fahrer können einen Fehler ___.", "machen"),
    ("assistance", "to provide first aid", "Erste Hilfe leisten",
     "Die Helferin konnte sofort Erste Hilfe ___.", "leisten"),
    ("application", "to submit an application", "einen Antrag stellen",
     "Für den Zuschuss muss ich einen Antrag ___.", "stellen"),
    ("contact", "to get in touch", "Kontakt aufnehmen",
     "Sie möchte mit dem Verein Kontakt ___.", "aufnehmen"),
    ("pause", "to take a break", "eine Pause machen",
     "Nach der langen Fahrt wollen wir eine Pause ___.", "machen"),
    ("effort", "to make an effort", "sich Mühe geben",
     "Beim Schreiben muss ich mir mehr Mühe ___.", "geben"),
    ("available", "to be available", "zur Verfügung stehen",
     "Die Räume werden uns auch morgen zur Verfügung ___.", "stehen"),
    ("provide", "to make something available", "etwas zur Verfügung stellen",
     "Die Schule möchte uns einen Raum zur Verfügung ___.", "stellen"),
    ("account", "to take something into account", "etwas in Betracht ziehen",
     "Wir sollten auch andere Termine in Betracht ___.", "ziehen"),
    ("responsibility", "to assume responsibility", "Verantwortung übernehmen",
     "Wer möchte für das Team Verantwortung ___?", "übernehmen"),
    ("measures", "to take measures", "Maßnahmen ergreifen",
     "Die Stadt muss schnell Maßnahmen ___.", "ergreifen"),
    ("agree", "to reach an agreement", "eine Vereinbarung treffen",
     "Wir möchten vor dem Umzug eine Vereinbarung ___.", "treffen"),
    ("consideration", "to show consideration for others", "Rücksicht nehmen auf + Akk.",
     "Im Lesesaal sollten alle aufeinander Rücksicht ___.", "nehmen"),
)


def study_cards() -> list[tuple[str, str, str, str, str, str]]:
    """Return (id, category, English, German headword, prompt, accepted answers)."""
    cards = list(_VERB_CARDS)
    for category, entries in (("prep", _PREPOSITIONS), ("phrase", _PHRASES)):
        for key, english, german, sentence, answer in entries:
            if category == "prep":
                instruction = "根据英文意思填入介词。"
            else:
                initials = " / ".join(dict.fromkeys(word[0] for word in answer.split("|")))
                instruction = f"填完整动词原形，首字母为 {initials}。"
            cards.append((f"{category}:{key}", category, english, german, f"{instruction}\n{sentence}", answer))
    return cards


def _six_tense_row(row):
    lemma, english, present, past, perfect = row
    aux, participle = perfect.split(" ", 1)
    past_aux, infinitive = ("war", "sein") if aux == "ist" else ("hatte", "haben")
    return (*row, f"{past_aux} {participle}", f"wird {lemma}", f"wird {participle} {infinitive}")


REFERENCE = {
    "常见不规则动词": (
        ("动词原形", "英语释义", "现在时（er）", "过去时（er）", "现在完成时（er）",
         "过去完成时（er）", "第一将来时（er）", "第二将来时（er）"),
        [_six_tense_row(row) for row in _IRREGULAR_REFERENCE + [
            ("werden", "to become", "wird", "wurde", "ist geworden"),
            ("essen", "to eat", "isst", "aß", "hat gegessen"),
            ("finden", "to find", "findet", "fand", "hat gefunden"),
            ("helfen", "to help", "hilft", "half", "hat geholfen"),
            ("schreiben", "to write", "schreibt", "schrieb", "hat geschrieben"),
            ("wissen", "to know a fact", "weiß", "wusste", "hat gewusst"),
            ("denken", "to think", "denkt", "dachte", "hat gedacht"),
            ("bringen", "to bring", "bringt", "brachte", "hat gebracht"),
        ]],
    ),
    "常见介词用法": (
        ("介词", "英语对应", "支配格", "常见用法", "德语例句"),
        [
            ("aus", "from / made of", "三格", "来自；由某种材料制成", "Der Tisch ist aus hellem Holz."),
            ("bei", "at / with", "三格", "在某人处；在某单位", "Ich wohne bei meiner Tante."),
            ("mit", "with / by", "三格", "和某人一起；使用工具", "Er fährt mit dem Bus."),
            ("nach", "after / to", "三格", "在……之后；去城市", "Nach dem Kurs fahre ich nach Berlin."),
            ("seit", "since / for", "三格", "自某时起，持续至今", "Er wohnt seit einem Jahr hier."),
            ("von", "from / of", "三格", "来源；来自某人", "Das Paket ist von meinem Bruder."),
            ("zu", "to", "三格", "前往某人处、某个目的地", "Wir gehen zu einer Freundin."),
            ("durch", "through", "四格", "穿过某地", "Wir laufen durch den Park."),
            ("für", "for", "四格", "为了；给", "Das Heft ist für meinen Sohn."),
            ("gegen", "against", "四格", "反对；对抗", "Das Team spielt gegen den Meister."),
            ("ohne", "without", "四格", "没有；不带", "Ohne meinen Schlüssel komme ich nicht hinein."),
            ("um", "around / at", "四格", "绕着；在某个钟点", "Alle sitzen um den Tisch."),
            ("an", "at / onto", "三格／四格", "位置（三格）／朝向边缘或表面（四格）", "Das Bild hängt an der Wand. Ich hänge es an die Wand."),
            ("auf", "on / onto", "三格／四格", "在上面（三格）／放到上面（四格）", "Es liegt auf dem Tisch. Ich lege es auf den Tisch."),
            ("in", "in / into", "三格／四格", "在内部（三格）／进入（四格）", "Er läuft im Park. Er läuft in den Park."),
            ("über", "above / about", "三格／四格", "位置（三格）；谈论的话题（四格）", "Die Lampe hängt über dem Tisch. Wir reden über den Film."),
            ("unter", "under", "三格／四格", "在下面（三格）／放到下面（四格）", "Sie sitzt unter dem Baum. Sie setzt sich unter den Baum."),
            ("wegen", "because of", "二格", "原因（标准书面语）", "Wegen des Regens bleiben wir hier."),
            ("während", "during", "二格", "在……期间（标准书面语）", "Während des Kurses bleibt das Handy aus."),
        ],
    ),
    "名词词性规律": (
        ("线索", "通常冠词", "例词", "辨析与例外"),
        [
            ("名词后缀 -ung", "die", "die Wohnung · die Zeitung", "der Sprung、der Schwung 的结尾不属于这个后缀。"),
            ("后缀 -heit、-keit", "die", "die Freiheit · die Möglichkeit", "去掉后缀后常可找到形容词，如 frei、möglich。"),
            ("后缀 -schaft", "die", "die Freundschaft · die Landschaft", "der Schaft 是独立名词；复合词 der Stiefelschaft 也是阳性。"),
            ("后缀 -tion、-ität", "die", "die Station · die Universität", "须辨认整个后缀；der Karton 只在拼写上相似。"),
            ("构成女性称谓的 -in", "die", "die Lehrerin · die Ärztin", "das Benzin 表示汽油，词尾不是女性称谓后缀。"),
            ("许多以 -e 结尾的名词", "常为 die", "die Straße · die Reise", "der Name、der Junge、das Ende 都是常用例外。"),
            ("指小后缀 -chen、-lein", "das", "das Mädchen · das Büchlein", "der Kuchen 的 -chen 不是指小后缀。"),
            ("动词原形名词化", "das", "das Lesen · das Essen", "保留不定式并大写；同源词另记，如 der Leser。"),
            ("后缀 -ment", "常为 das", "das Dokument · das Instrument", "der Moment 表示时刻；der Zement 表示水泥。"),
            ("后缀 -tum", "多为 das", "das Eigentum · das Wachstum", "der Irrtum、der Reichtum 为阳性。"),
            ("后缀 -ling、-ismus", "der", "der Lehrling · der Tourismus", "可辨认出这两个构词后缀时，名词为阳性。"),
            ("月份、星期、四季的名称", "der", "der Mai · der Montag · der Winter", "类别词 die Woche、die Jahreszeit 另记。"),
            ("复合名词", "随末尾核心名词", "das Wörterbuch · die Haustür", "das Buch、die Tür 决定冠词，前半部分不影响词性。"),
        ],
    ),
    "固定搭配": (
        ("德语搭配", "英语释义", "德语例句"),
        [(german, english, sentence.replace("___", answer.split("|")[0]))
         for _, english, german, sentence, answer in _PHRASES],
    ),
}

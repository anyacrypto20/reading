#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Перевірка чернетки повідомлення клієнту на заборонені слова і структури.

Використання:
    python3 tools/lint.py draft.txt
    cat draft.txt | python3 tools/lint.py
    python3 tools/lint.py -t "текст одним рядком"

Код виходу: 0 якщо чисто, 1 якщо є порушення.
"""

import re
import sys
import unicodedata

RED = "\033[91m"
YEL = "\033[93m"
GRN = "\033[92m"
DIM = "\033[2m"
OFF = "\033[0m"


def norm(s):
    """Прибрати апострофи-варіанти, щоб регекси ловили всі написання."""
    return s.replace("’", "'").replace("ʼ", "'").replace("`", "'")


# ---------------------------------------------------------------- правила

# (регекс, рівень, пояснення)
# рівень: STOP = ніколи, WARN = подивитись очима
RULES = [
    # --- абсолютні заборони ---
    (r"\bсаме\b", "STOP",
     "«саме» заборонене повністю. Переписати речення без нього."),

    (r"(?:^|[.!?]\s|\n)\s*(?:дійсно|справді|власне|насправді)\b", "STOP",
     "підсилювач-паразит на початку речення"),

    (r"\bпо суті\b|\bяк такий\b|\bне що інше як\b|\bбільше того\b|\bпо-людськи\b", "STOP",
     "підсилювач-паразит"),

    (r"—|–", "STOP",
     "тире заборонене як пунктуація"),

    (r"\bі саме\b|\bа саме\b", "STOP", "заборонений конектор"),

    (r"\bі ось (?:де|що|тут|чому)\b", "STOP", "заборонений конектор"),

    (r"\bі в ту секунду\b|\bв ту саму секунду\b", "STOP", "заборонений конектор"),

    (r"\bі головне\b|\bа головне\b|\bале найважливіше\b|\bтепер найважливіше\b|\bі найголовніше\b",
     "STOP", "заборонений конектор"),

    (r"\bперше,? що (?:прийшло|відчув|відчула|побачив|побачила)\b", "STOP",
     "заборонений конектор"),

    (r"\bдавай(?:те)? (?:розберемось|зануримось)\b", "STOP", "заборонена фраза"),

    (r"\bу сучасному світі\b|\bважливо розуміти\b", "STOP", "загальний зачин"),

    # --- поради клієнту ---
    (r"\b(?:не пиши|не писала|не перевіряй|не рахуй|не сиди|не чекай|не роби так|"
     r"не носи|не поспішай|не дзвони)\b", "STOP",
     "порада клієнту про його поведінку"),

    (r"\b(?:займись собою|відпусти ситуацію|подбай про себе|бережи себе|"
     r"довірся процесу|дозволь собі|проживи ці дні|час лікує|будь терплячою|"
     r"все буде добре)\b", "STOP",
     "порожня порада"),

    (r"\bти сильніша?,? ніж\b|\bце нормально,? що ти\b", "STOP",
     "порада-втішання"),

    # --- структури ---
    (r"\bне\s+[^,.!?]{2,40},\s*а\s+", "STOP",
     "конструкція «не X, а Y» заборонена"),

    (r"\bне просто\s+[^,.!?]{2,40},\s*а\b", "STOP",
     "конструкція «не просто X, а Y» заборонена"),

    (r"\bце не про\s+[^,.!?]{2,40},\s*а про\b", "STOP",
     "конструкція «це не про X, а про Y» заборонена"),

    # --- ярлики і афоризми ---
    (r"\bце (?:її|його) справжн\w+ відповідь\b|\bце добрий знак\b|"
     r"\bв такі хвилини людина не грає\b|\bце патерн,? який повторюється\b",
     "STOP", "готовий ярлик-висновок"),

    (r"\b(?:чоловіки|жінки)\s+(?:такого складу\s+)?(?:завжди|ніколи|не\s+\w+ють)\b",
     "STOP", "узагальнення про чоловіків/жінок"),

    (r"\b(?:чоловік|жінка)\s+(?:іде|йде|робить|мовчить|повертається)\s+[^.!?]{0,30}тоді,?\s+коли\b",
     "STOP", "афористичне узагальнення"),

    # --- оформлення ---
    (r"^\s*[-*•]\s+", "STOP", "маркований список"),
    (r"^\s*\d+[.)]\s+", "STOP", "нумерований список"),
    (r"«[^»]{1,60}»|\"[^\"]{1,60}\"", "WARN",
     "лапки: дозволені тільки для цитати слів партнера, не для драматизму"),

    # --- м'які попередження ---
    (r"\bперше[,.]?\s|\bдруге[,.]?\s|\bтретє[,.]?\s", "WARN",
     "замаскована нумерація всередині прози"),

    (r"\bбо там відкрилось\b|\bскажу тобі більше\b|\bі ось що важливо\b|"
     r"\bі це найцікавіше\b", "WARN",
     "анонс замість змісту"),

    (r"\bпочну з того,? що\b|\bпродовжую з того,? на чому\b", "WARN",
     "службова рамка, починати одразу з факту"),

    (r"\bі це означає,? що\b|\bі за цим стоїть більше\b|\bі ось чому це важливо\b",
     "WARN", "самопояснення: факт має працювати сам"),

    (r"\bколи зручно\b|\bколи буде нагода\b|\bколи будеш готов\w+\b", "WARN",
     "сабмісивне запрошення: читається як «мені нема чого тобі сказати»"),
]

START_SEE = re.compile(r"(?:^|\n)\s*(?:і\s+|а\s+)?я\s+(?:бачу|відчуваю)\b", re.I)
EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF☀-➿⬀-⯿️❤]+"
)


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]


def check(text):
    text = norm(text)
    lines = text.split("\n")
    stops, warns = [], []

    for rule, level, why in RULES:
        rx = re.compile(rule, re.I | re.M)
        for m in rx.finditer(text):
            ln = text[:m.start()].count("\n") + 1
            frag = m.group(0).strip()
            if len(frag) > 50:
                frag = frag[:47] + "..."
            (stops if level == "STOP" else warns).append((ln, frag, why))

    # «я бачу / я відчуваю» на початку повідомлення — максимум 1 за чат
    see = START_SEE.findall(text)
    n_see = len(START_SEE.findall(text))
    if n_see > 1:
        stops.append((0, f"{n_see} разів",
                      "«я бачу/відчуваю» на початку — максимум 1 за весь чат"))

    # емодзі
    n_emo = sum(len(m) for m in EMOJI.findall(text))
    if n_emo > 2:
        stops.append((0, f"{n_emo} шт", "емодзі: максимум 1–2, тільки в кінці"))

    # великі літери на початку речень (крім імен латиницею)
    caps = 0
    for s in sentences(text):
        first = s.lstrip("«\"'(")[:1]
        if first and first.isupper() and not re.match(r"[A-Z]", first):
            caps += 1
    if caps > 2:
        warns.append((0, f"{caps} речень",
                      "великі літери на початку: писати з малої, крім імен"))

    # рубані речення підряд
    sl = sentences(text)
    run = 0
    for i, s in enumerate(sl):
        if len(s.split()) <= 4:
            run += 1
            if run >= 3:
                warns.append((0, " / ".join(sl[i - 2:i + 1])[:70],
                              "три короткі речення підряд: з'єднати конекторами"))
                run = 0
        else:
            run = 0

    # синтаксичний тік: усе нанизане через «бо» та «і»
    words = re.findall(r"\b\w+\b", text.lower())
    n_words = max(len(words), 1)
    n_bo = sum(1 for w in words if w == "бо")
    n_expl = n_bo + len(re.findall(r"\bтому що\b|\bчерез те,? що\b|\bадже\b|\bоскільки\b",
                                   text.lower()))
    if n_bo >= 3 or n_expl >= 4 or (n_words >= 120 and n_expl / n_words > 0.012):
        stops.append((0, f"пояснень {n_expl} ({n_bo} «бо»)",
                      "текст пояснює себе: дати факт і зупинитись, він працює сам"))
    for i, s in enumerate(sentences(text)):
        n_i = len(re.findall(r"(?<=[\s,])і\s", " " + s.lower()))
        if n_i >= 4:
            warns.append((0, s[:70],
                          "ланцюг через «і»: розбити речення"))
        n_bez = len(re.findall(r"\bбез\s", s.lower()))
        if n_bez >= 2:
            stops.append((0, s[:70],
                          "ланцюг «без того, без цього»: сказати, що є, замість переліку чого немає"))

    # шаблон «він з тих, хто...» і типізація людини
    TYPE_RX = re.compile(
        r"\bз тих,?\s+(?:хто|що|які)\b"
        r"|\bз тих\s+(?:чоловіків|жінок|людей)\b"
        r"|\bтакого\s+(?:складу|типу|ґатунку)\b"
        r"|\bлюдина\s+такого\b"
        r"|\bчоловік(?:и|ові)?\s+так(?:ого|і)\b",
        re.I)
    for m in TYPE_RX.finditer(text):
        ln = text[:m.start()].count("\n") + 1
        stops.append((ln, m.group(0).strip(),
                      "шаблон «він з тих, хто»: описати цю людину, а не її тип"))

    # визначення через заперечення: «мовчання це не байдужість», «це не сервіс»
    # фіксуємо тільки замкнену формулу: після неї крапка або кома
    VERB_TAIL = re.compile(
        r"(?:ось|ась|ись|ється|ються|ає|яє|ить|ать|ять|ують|уть|ешся|имеш)$"
        r"|^(?:буде|було|стане|вийде|піде|прийде|зміниться|значить|означає)$",
        re.I)
    DEF_RX = re.compile(
        r"\b(?:це|воно)\s+(?:вже\s+)?не\s+(?:про\s+)?(\w+)(?=\s*[.,!]|\s*$)"
        r"|\b\w+\s+це\s+не\s+(\w+)(?=\s*[.,!]|\s*$)",
        re.I | re.M)
    for m in DEF_RX.finditer(text):
        if VERB_TAIL.search(m.group(1) or m.group(2) or ""):
            continue
        ln = text[:m.start()].count("\n") + 1
        stops.append((ln, m.group(0).strip(),
                      "визначення через заперечення: сказати, чим воно є, і зупинитись"))

    # пивот «це не про нього, це про тебе»
    PIVOT_RX = re.compile(r"не\s+про\s+\w+[.,]?\s+(?:це\s+)?про\s+", re.I)
    for m in PIVOT_RX.finditer(text):
        ln = text[:m.start()].count("\n") + 1
        stops.append((ln, m.group(0).strip(),
                      "пивот «не про X, про Y»: прибрати, залишити тільки Y"))

    # нагнітання через ряд заперечень: «не сварилась, не кричала, не чекала»
    for s in sentences(text):
        if len(re.findall(r"(?:^|[\s,])не\s+\w+(?:лась|лася|ла|ли|в|ив)\b", s.lower())) >= 3:
            stops.append((0, s[:70],
                          "ряд заперечень перед «ти просто»: сказати, що було, без розгону"))

    # канцелярит і слова-затички
    OFFICE_RX = re.compile(
        r"\bконкретн\w*\b|\bдан(?:ий|а|е|ої|ому)\b|\bпевн(?:ою мірою|ий момент)\b"
        r"|\bвідбува(?:ється|ються|тиметься)\b|\bмає місце\b|\bу зв'язку з\b"
        r"|\bщодо того\b|\bстосовно того\b|\bз цього приводу\b",
        re.I)
    office = [m.group(0) for m in OFFICE_RX.finditer(text)]
    if len(office) >= 2:
        stops.append((0, ", ".join(office[:4]),
                      "канцелярит: сказати простіше, як говорять уголос"))

    # афористичне порівняння «сильніше за будь-яку сварку»
    APHOR_RX = re.compile(
        r"(?:більше|сильніше|важче|гірше|дорожче|вагоміше)\s+(?:за|ніж)\s+будь[- ]як",
        re.I)
    for m in APHOR_RX.finditer(text):
        ln = text[:m.start()].count("\n") + 1
        stops.append((ln, m.group(0).strip(),
                      "афористичне порівняння «сильніше за будь-яку»: прибрати"))

    # питання в кінці кожного повідомлення
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) >= 3:
        q = sum(1 for b in blocks if b.rstrip().endswith("?"))
        if q >= len(blocks) - 1:
            warns.append((0, f"{q} з {len(blocks)}",
                          "питання в кінці майже кожного блоку"))

    return stops, warns


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "-t":
        text = " ".join(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] != "-":
        with open(sys.argv[1], encoding="utf-8") as f:
            text = f.read()
    else:
        text = sys.stdin.read()

    stops, warns = check(text)

    def show(items, colour, tag):
        seen = set()
        for ln, frag, why in items:
            key = (frag.lower(), why)
            if key in seen:
                continue
            seen.add(key)
            where = f"рядок {ln}" if ln else "весь текст"
            print(f"{colour}{tag}{OFF} {DIM}{where}{OFF}  {frag}")
            print(f"      {why}")

    if stops:
        print(f"\n{RED}ПОРУШЕННЯ ({len(stops)}){OFF}")
        show(stops, RED, "STOP")
    if warns:
        print(f"\n{YEL}ПЕРЕВІРИТИ ОЧИМА ({len(warns)}){OFF}")
        show(warns, YEL, "WARN")

    if not stops and not warns:
        print(f"{GRN}чисто{OFF}")
        return 0
    if not stops:
        print(f"\n{GRN}жорстких порушень немає{OFF}")
        return 0

    print(f"\n{RED}не відправляти, переписати{OFF}")
    return 1


if __name__ == "__main__":
    sys.exit(main())

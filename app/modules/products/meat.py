"""Words that name something no vegetarian eats: meat, poultry, fish, seafood, fish sauce, shrimp paste, oyster sauce,
gelatin, lard and bone broth, in Vietnamese and English.

`find` gets text from which denials ("không chứa thịt") and "có thể chứa" clauses are already taken out (field_checks._read)
and leaves out the vegetarian look-alikes: "chả cá chay", "nấm đùi gà", "ruốc nấm", "hương bò (thực vật)". A hint for people:
it never refuses anything, and its silence proves nothing (a word that is not in the list is not seen)."""

import re

_MEAT = ["thịt", "bò", "heo", "lợn", "xúc xích", "lạp xưởng", "giăm bông", "chà bông", "ruốc", "giò lụa", "chả lụa"]
_POULTRY = ["gà", "vịt", "ngỗng", "chim cút"]
_FISH = ["cá"]
_SEAFOOD = ["hải sản", "tôm", "tép", "mực", "bạch tuộc", "cua", "ghẹ", "nghêu", "ngao", "sò", "ốc", "hàu", "hến", "bào ngư", "hải sâm"]
_SAUCES = ["nước mắm", "mắm", "mắm tôm", "mắm ruốc", "mắm tép", "mắm nêm", "dầu hào", "sốt hào", "xốt hào"]
_GELATIN = ["gelatin", "gelatine"]
_LARD = ["mỡ heo", "mỡ lợn", "mỡ bò", "mỡ gà", "mỡ cá", "mỡ động vật", "tóp mỡ"]
_BROTH = ["nước hầm xương", "nước dùng xương", "nước cốt xương", "nước xương", "hầm xương", "xương hầm", "bột xương", "xương heo", "xương lợn",
          "xương bò", "xương gà", "xương cá", "xương ống"]
ENGLISH = {"meat", "beef", "pork", "bacon", "chicken", "duck", "fish", "tuna", "salmon", "anchovy", "anchovies", "seafood", "shrimp", "prawn",
           "crab", "squid", "oyster", "fish sauce", "shrimp paste", "oyster sauce", "lard", "tallow", "bone broth", "bone stock"}
WORDS = [*_MEAT, *_POULTRY, *_FISH, *_SEAFOOD, *_SAUCES, *_GELATIN, *_LARD, *_BROTH, *sorted(ENGLISH)]


def any_of(words) -> str:
    return "|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True))


# Neighbouring words are one phrase: "thịt gà", "nước mắm cá". What stands before or after it is judged for the whole phrase.
_PHRASE = re.compile(rf"(?<!\w)(?:{any_of(WORDS)})(?: (?:{any_of(WORDS)}))*(?!\w)")

_BEFORE = re.compile(
    r"(?<!\w)(?:(?<!gia )(?:hương|mùi|vị)(?: liệu| vị| của)*|(?<!thuần )(?<!ăn )chay|giả|thay|thay thế|thay cho|giống|giống như|như|hình|hình con"
    r"|nấm(?: (?:đùi|chân|lưỡi|gan|tai|mào|đầu))?|rau(?: (?:diếp|giấp|chân|càng|mào))?|cải chân|câu chân|(?:diếp|giấp|dấp|mào)"
    r"|vegan|vegetarian|veggie|mock|imitation|meatless|plant[- ]based) $")
# Only directly behind a phrase that starts (or ends) with the given word.
_BEFORE_WORD = {"gà": r"(?:trứng|trứng muối|lòng đỏ|lòng trắng)", "vịt": r"(?:trứng|trứng muối|lòng đỏ|lòng trắng)", "chim cút": r"trứng", "ngỗng": r"trứng",
                "bò": r"(?:sữa|sữa tươi|phô mai)", "mực": r"(?:hộp|bút)"}
_AFTER_WORD = {
    "cá": r"nhân|thể|biệt|phê|chua|rốt|tím|na", "bò": r"khai|húc|cười|lạt|đậu phộng|\(?từ sữa", "mực": r"in|nước|viết", "ốc": r"quế|vít",
    "tép": r"tỏi|hành|cam|bưởi|chanh|quýt|sả", "thịt": r"quả|trái|dừa|xoài|mít|chuối|táo|bưởi|cà chua|lá",
    "oyster": r"mushrooms?", "beef": r"tomato(?:es)?"}
_FILLED = r"(?:thịt|ruốc|chà bông|xúc xích|lạp xưởng|giăm bông|giò lụa|chả lụa)"  # shapes that are also made of plants: "ruốc nấm"
_PLANT = r"(?:nấm|đậu|mít|rau|củ|hạt|đạm đậu|đạm thực vật|từ đậu|từ nấm|từ đạm|từ thực vật|lúa mì|mì căn)(?!\w)"
_CHAY = r"(?:(?<!ăn )chay|(?<!dầu )(?<!béo )(?<!bơ )thực vật|giả|vegan|vegetarian)(?!\w)"
# "viên chay", "lát tẩm gia vị chay", also "(chay)" and "(nấm, đậu nành)"; "và", "với" start another thing.
_AFTER = re.compile(rf" (?:(?!(?:và|với|không|hoặc|hay|cùng|kèm)(?!\w))\w+ ){{0,3}}{_CHAY}| ?(?:\w+ ){{0,3}}\([^)]*?(?:{_CHAY}|(?<!\w)(?:nấm|đậu nành|đạm đậu)(?!\w))"
                    r"|[- ](?:free|flavou?r(?:ed|ing)?|substitute|alternative|analogue)(?!\w)")
_AFTER_FILLED = re.compile(rf" {_PLANT}")


def find(text: str) -> list[str]:
    """The phrases of a normalised, flattened text that name an animal ingredient, each once."""
    found = []
    for m in _PHRASE.finditer(text):
        phrase, before, after = m.group(0), text[:m.start()], text[m.end():]
        if _BEFORE.search(before) or _AFTER.match(after):
            continue
        if re.fullmatch(_FILLED, phrase) and _AFTER_FILLED.match(after):
            continue
        if any(phrase == w and re.search(rf"(?<!\w){p} $", before) for w, p in _BEFORE_WORD.items()):
            continue
        if any((phrase == w or phrase.endswith(" " + w)) and re.match(rf" (?:{p})(?!\w)", after) for w, p in _AFTER_WORD.items()):
            continue
        found.append(phrase)
    return list(dict.fromkeys(found))

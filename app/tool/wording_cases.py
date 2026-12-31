#!/usr/bin/env python3
"""Write test/wording_cases.json: the website's own answers, which the app's wording is tested against.

    python3 tool/wording_cases.py

Run it from this folder after changing the wording in site/pages.py, then make lib/wording.dart match.
"""
import json, pathlib, random, sys

here = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(here.parent / "site"))
import pages

rng = random.Random(1)
platforms = ["1", "2", "3", "3A", "10", "0", "A", "DFL", "TBC", "", "12b"]
sizes = ["2", "3", "4", "8", "12", "1", "0", "?"]


def some(names, most=4):
    chosen = rng.sample(names, rng.randint(0, most))
    # small counts make ties and halves common
    return json.dumps({n: rng.choice([1, 1, 2, 3, 5, 7, 9, 18]) for n in chosen}) if chosen else None


rows = [{"used": used, "lengths": None, "booked": booked, "normally": normally, "hidden": hidden, "last": False}
        for used in (None, '{"1": 7, "2": 3}', '{"1": 7, "2": 2, "3": 1}', '{"1": 7, "2": 1, "3": 1, "4": 1}', '{"3": 3, "6": 3, "1": 1}', '{"1": 1, "2": 1, "3": 1}',
                     '{"6": 2, "DFL": 1}', '{"DFL": 4}', '{"1": 1}', '{"1": 9, "2": 1}', '{"1": 4, "2": 3, "3": 3}', '{"1": 3, "DFL": 4, "2": 3}', '{"1": 199, "2": 1}')
        for booked, normally in ((None, None), ("1", None), ("3", None), ("2", "3"), ("1", "3"), ("UPL", "1"))
        for hidden in (False, True)]
rows += [{"used": some(platforms), "lengths": some(sizes), "booked": rng.choice([None, *platforms]), "normally": rng.choice([None, None, *platforms]),
          "hidden": rng.random() < .4, "last": rng.random() < .2} for _ in range(400)]

cases = []
for r in rows:
    row = {"used": r["used"], "lengths": r["lengths"], "booked_plat": r["booked"]}
    cases.append({**r, "verdict": pages.verdict(row, r["hidden"], r["normally"], r["last"]), "runner_up": pages.runner_up(row, r["normally"]), "length": pages.length(row)})
(here / "test/wording_cases.json").write_text("[\n" + ",\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n]\n")
print(f"{len(cases)} cases")

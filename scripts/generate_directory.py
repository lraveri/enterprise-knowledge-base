import json
import random
import sys
import unicodedata
from pathlib import Path

NAMED_EMPLOYEES = [
    ("Giulia Rossi", "IT", "employee", "engineering", []),
    ("Marco Bianchi", "IT", "employee", "people", ["people-team"]),
    ("Luca Ferri", "IT", "employee", "sales", []),
    ("Lucía Fernández", "ES", "employee", "sales", ["managers"]),
    ("Emma Tremblay", "CA", "employee", "product", []),
    ("Noah Smith", "US", "employee", "finance", ["managers"]),
    ("Olivia Johnson", "US", "contractor", "engineering", []),
]
INACTIVE = {"luca.ferri@example.com"}

FIRST_NAMES = {
    "IT": ["Alessandro", "Chiara", "Francesca", "Matteo", "Sara", "Davide", "Elena", "Paolo"],
    "ES": ["Javier", "Carmen", "Pablo", "Marta", "Diego", "Laura", "Sergio", "Ana"],
    "CA": ["Liam", "Chloé", "Ethan", "Sophie", "Gabriel", "Maya", "Nathan", "Léa"],
    "US": ["James", "Ava", "Benjamin", "Mia", "Lucas", "Harper", "Henry", "Ella"],
}
LAST_NAMES = {
    "IT": ["Conti", "Greco", "Marino", "Gallo", "Costa", "Fontana", "Rinaldi", "Moretti"],
    "ES": ["García", "Martínez", "López", "Sánchez", "Romero", "Navarro", "Torres", "Ruiz"],
    "CA": ["Roy", "Gagnon", "Côté", "Wilson", "Leblanc", "Martin", "Bouchard", "Taylor"],
    "US": ["Brown", "Davis", "Miller", "Garcia", "Moore", "Clark", "Lewis", "Walker"],
}
DEPARTMENTS = ["engineering", "sales", "product", "finance", "marketing", "customer-success"]


def ascii_slug(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if char.isascii()).replace(" ", "")


def email_for(name: str) -> str:
    first, last = name.lower().split(" ", 1)
    return f"{ascii_slug(first)}.{ascii_slug(last)}@example.com"


def employee(name, country, employment_type, department, extra_groups, active=True):
    groups = ["contractors"] if employment_type == "contractor" else ["all-employees"]
    groups += [department, *extra_groups]
    return {
        "email": email_for(name),
        "name": name,
        "country": country,
        "employment_type": employment_type,
        "department": department,
        "groups": groups,
        "active": active,
    }


def generate(seed: int = 7, per_country: int = 11) -> list[dict]:
    rng = random.Random(seed)
    people = [
        employee(*spec, active=email_for(spec[0]) not in INACTIVE) for spec in NAMED_EMPLOYEES
    ]
    taken = {person["email"] for person in people}
    for country in ["IT", "ES", "CA", "US"]:
        for _ in range(per_country):
            while True:
                name = f"{rng.choice(FIRST_NAMES[country])} {rng.choice(LAST_NAMES[country])}"
                if email_for(name) not in taken:
                    break
            taken.add(email_for(name))
            employment_type = "contractor" if rng.random() < 0.15 else "employee"
            extra = ["managers"] if employment_type == "employee" and rng.random() < 0.2 else []
            people.append(employee(name, country, employment_type, rng.choice(DEPARTMENTS), extra))
    return people


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "data/sources/directory/employees.json")
    target.write_text(json.dumps(generate(), indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {target}")

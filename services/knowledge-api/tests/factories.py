"""Builders for the JSON bodies used in tests."""


def node(type: str, name: str, **properties: object) -> dict:
    return {"type": type, "name": name, "properties": properties}


def relationship(type: str, start: tuple[str, str], end: tuple[str, str]) -> dict:
    return {
        "type": type,
        "from": {"type": start[0], "name": start[1]},
        "to": {"type": end[0], "name": end[1]},
    }


MARIA = ("Contractor", "Maria Lopez")
TOWER = ("Project", "Riverside Tower")
ELECTRICAL = ("Skill", "Electrical")

MARIA_KNOWS_ELECTRICAL = relationship("HAS_SKILL", MARIA, ELECTRICAL)
TOWER_NEEDS_ELECTRICAL = relationship("REQUIRES_SKILL", TOWER, ELECTRICAL)
MARIA_ON_TOWER = relationship("ASSIGNED_TO", MARIA, TOWER)


def source(title: str = "Contract", text: str = "Electrical work.", **facts: list) -> dict:
    return {"title": title, "text": text, **facts}


def tower_contract(**changes: object) -> dict:
    body = source(
        title="Riverside Tower contract",
        text="All electrical work on Riverside Tower requires a certified contractor.",
        nodes=[node(*TOWER, status="planned", location="Boston"), node(*ELECTRICAL)],
        relationships=[TOWER_NEEDS_ELECTRICAL],
    )
    return body | changes

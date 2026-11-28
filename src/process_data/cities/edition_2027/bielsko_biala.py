import re
from collections import defaultdict
from contextlib import closing

from openpyxl import load_workbook

from process_data.cities.edition_2027.common import (
    Pool,
    Project,
    greedy,
    money,
    official_results,
    write_election,
)


CITY = "Bielsko-Biała"
CITYWIDE = {
    "Ogólnomiejskie rowerowe": ("Cycling Projects", 6_200_000),
    "Ogólnomiejskie pozostałe": ("Other Projects", 1_000_000),
}
SKIP_COMMENT = (
    "When a project does not fit the remaining budget, the city considers the next "
    "affordable project only if it received at least 2% of the valid votes."
)
LESZCZYNY_COMMENT = (
    "The city selected the citywide project OBB021 (Pumptrack w Straconce! Budowa "
    "wyczekiwanej atrakcji, 1119 votes) over the conflicting district project "
    "17-OBB002 (148 votes) on the same site. It selected project 17-OBB001 "
    "(143 votes) in Leszczyny."
)


def read_projects(source):
    official = official_results(source / "bielsko.html")
    projects = {}
    with closing(
        load_workbook(source / "raport_2026_11_16.xlsx", read_only=True, data_only=True)
    ) as book:
        for sheet in book.worksheets[1:]:
            pool = sheet.title
            for row in sheet.iter_rows(min_row=2, values_only=True):
                if (
                    row[1] is None
                    and isinstance(row[0], str)
                    and not row[0].startswith("Głosów")
                ):
                    pool = " ".join(row[0].split())
                if not isinstance(row[0], int):
                    continue
                key, name, votes, cost = str(row[1]), row[2], row[4], money(row[-1])
                official_votes, selected, official_cost = official[key]
                if key in projects or official_votes != votes or official_cost != cost:
                    raise ValueError(
                        f"{CITY}: project report and official result differ for {key}"
                    )
                projects[key] = Project(name, pool, cost, votes, selected)
    if projects.keys() != official.keys() or len(projects) != 60:
        raise ValueError(f"{CITY}: project set differs from the official results")
    return projects


def read_ballots(source, projects):
    grouped = defaultdict(lambda: defaultdict(list))
    metadata = {}
    with closing(
        load_workbook(source / "glosy_2026_11_16.xlsx", read_only=True, data_only=True)
    ) as book:
        for row in book.active.iter_rows(min_row=2, values_only=True):
            voter, method, status, marked = row[1:5]
            if status != "Ważny":
                continue
            if voter in metadata:
                raise ValueError(f"{CITY}: duplicate valid ballot identifier")
            metadata[voter] = {
                "age": row[7],
                "sex": {"Kobieta": "F", "Mężczyzna": "M"}[row[5]],
                "voting_method": {"elektroniczny": "internet", "papierowy": "paper"}[
                    method
                ],
                "neighborhood": row[6],
            }
            for key in re.findall(r"\bNr\s+([\w-]+)\.", marked):
                pool = projects[key].pool
                if voter in grouped[pool]:
                    raise ValueError(
                        f"{CITY}: more than one choice on a ballot in {pool}"
                    )
                grouped[pool][voter].append((key, 1))
    return grouped, metadata


def process(source, output):
    projects = read_projects(source)
    grouped, metadata = read_ballots(source, projects)
    pools = {}
    for name in grouped:
        if name in CITYWIDE:
            subunit, budget = CITYWIDE[name]
            level = "Municipal"
        else:
            subunit, budget, level = name, 100_000, "Local"
        rule, comment = "greedy-custom", SKIP_COMMENT
        if name == "Leszczyny":
            local = {key: p for key, p in projects.items() if p.pool == name}
            if {key for key, p in local.items() if p.selected} != {"17-OBB001"} or (
                greedy(local, budget) != {"17-OBB002"}
                or not projects["OBB021"].selected
            ):
                raise ValueError(
                    f"{CITY}: Leszczyny conflict differs from the documented outcome"
                )
            rule, comment = "greedy-exclusive", LESZCZYNY_COMMENT
        pools[name] = Pool(
            budget,
            "choose-1",
            rule,
            f"{level} PB in {CITY}, {subunit}",
            subunit=subunit,
            comment=comment,
        )
    write_election(
        output,
        CITY,
        13,
        ("05.10.2026", "19.10.2026"),
        projects,
        grouped,
        pools,
        metadata,
    )

import re
from collections import defaultdict
from contextlib import closing

from openpyxl import load_workbook

from process_data.cities.edition_2027.common import (
    Pool,
    Project,
    money,
    official_results,
    write_election,
)


CITY = "Ruda Śląska"


def read_projects(source):
    official = official_results(source / "ruda.html")
    projects = {}
    path = source / "UJ_wyniki sumaryczne_2027.xlsx"
    with closing(load_workbook(path, read_only=True, data_only=True)) as book:
        for sheet in book.worksheets[1:]:
            for row in sheet.iter_rows(min_row=2, values_only=True):
                if not isinstance(row[0], int):
                    continue
                key, name, score, votes = str(row[1]), row[2], row[5], row[7]
                cost = money(row[-1])
                official_score, selected, official_cost = official[key]
                if (
                    key in projects
                    or official_score != score
                    or (official_cost is not None and official_cost != cost)
                ):
                    raise ValueError(
                        f"{CITY}: project report and official result differ for {key}"
                    )
                projects[key] = Project(name, sheet.title, cost, votes, selected, score)
    if projects.keys() != official.keys() or len(projects) != 25:
        raise ValueError(f"{CITY}: project set differs from the official results")
    return projects


def process(source, output):
    projects = read_projects(source)
    grouped = defaultdict(lambda: defaultdict(list))
    metadata = {}
    with closing(
        load_workbook(source / "UJ_głosy_2026.xlsx", read_only=True, data_only=True)
    ) as book:
        for row in book.active.iter_rows(min_row=2, values_only=True):
            voter, method, status, _, marked, sex = row[:6]
            if status != "Ważny":
                continue
            if voter in metadata:
                raise ValueError(f"{CITY}: duplicate valid ballot identifier")
            metadata[voter] = {
                "sex": {"Kobieta": "F", "Mężczyzna": "M"}[sex],
                "voting_method": {"elektroniczny": "internet", "papierowy": "paper"}[
                    method
                ],
            }
            for points, key in re.findall(
                r"(\d+)\s*PKT\s*-\s*Nr\s*(\d+)\.", marked, re.I
            ):
                grouped[projects[key].pool][voter].append((key, int(points)))
    pools = {
        name: Pool(
            budget,
            "ordinal",
            "greedy-exclusive",
            f"Municipal PB in {CITY}, {subunit}",
            subunit=subunit,
            threshold=30,
        )
        for name, subunit, budget in (
            ("Małe", "small", 5_000_000),
            ("Duże", "large", 1_800_000),
        )
    }
    write_election(
        output,
        CITY,
        14,
        ("07.09.2026", "18.09.2026"),
        projects,
        grouped,
        pools,
        metadata,
    )

import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from difflib import SequenceMatcher

import pdfplumber
from openpyxl import load_workbook

from process_data.cities.edition_2027.common import (
    Pool,
    Project,
    count,
    money,
    read_html,
    text,
    write_election,
)


CITY = "Gdańsk"
REGULAR = "Budżet Obywatelski"
GREEN = "Zielony Budżet Obywatelski"
CITYWIDE = "Ogólnomiejski"
FUNDED_COLORS = {(0.993, 0.765, 0.0), (0.769, 0.863, 0.557)}


def normalized_key(value):
    return "".join(
        c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum()
    )


def read_ballots(path):
    totals = Counter()
    selections = defaultdict(dict)
    metadata = {}
    with closing(load_workbook(path, read_only=True, data_only=True)) as book:
        for voter, age, sex, points, title, program, area in book.active.iter_rows(
            min_row=2, values_only=True
        ):
            key = (program, area, title)
            if key in selections[voter]:
                raise ValueError(f"{CITY}: repeated project on a ballot in {area}")
            selections[voter][key] = points
            demographics = {"age": age, "sex": {"K": "F", "M": "M"}[sex]}
            if metadata.setdefault(voter, demographics) != demographics:
                raise ValueError(
                    f"{CITY}: inconsistent metadata for one ballot identifier"
                )
            totals[key] += points
    return totals, selections, metadata


def read_official_results(path):
    results = []
    with pdfplumber.open(path) as pdf:
        for page_number, page in enumerate(pdf.pages[4:64], 5):
            for table in page.find_tables():
                header, *rows = table.extract()
                if header != ["tytuł", "koszt", "punkty"]:
                    raise ValueError(
                        f"{CITY}: unexpected results table on page {page_number}"
                    )
                for (name, cost, points), row in zip(rows, table.rows[1:], strict=True):
                    left, top, right, bottom = row.cells[2]
                    x, y = (left + right) / 2, (top + bottom) / 2
                    colors = [
                        rect["non_stroking_color"]
                        for rect in page.rects
                        if rect["x0"] < x < rect["x1"]
                        and rect["top"] < y < rect["bottom"]
                    ]
                    # The city highlights funded projects in the score column.
                    selected = int(bool(colors) and colors[-1] in FUNDED_COLORS)
                    results.append(
                        (
                            (page_number, table.bbox),
                            name,
                            money(cost),
                            count(points),
                            selected,
                        )
                    )
    return results


def reconcile(official, totals):
    ballots_by_title = defaultdict(list)
    for key in totals:
        ballots_by_title[normalized_key(key[2])].append(key)
    matches = {}
    pending = []
    table_pools = defaultdict(set)
    for table, title, cost, score, selected in official:
        candidates = [
            key
            for key in ballots_by_title[normalized_key(title)]
            if key not in matches and totals[key] == score
        ]
        if len(candidates) != 1:
            pending.append((table, title, cost, score, selected))
            continue
        key = candidates[0]
        matches[key] = (title, cost, score, selected)
        table_pools[table].add(key[:2])

    if any(len(pools) != 1 for pools in table_pools.values()):
        raise ValueError(f"{CITY}: mixed ballot pools in an official results table")
    for table, title, cost, score, selected in pending:
        title_key = normalized_key(title)
        pools = table_pools[table]
        candidates = sorted(
            (
                (SequenceMatcher(None, title_key, normalized_key(key[2])).ratio(), key)
                for key in totals.keys() - matches.keys()
                if not pools or key[:2] in pools
            ),
            reverse=True,
        )
        if (
            not candidates
            or candidates[0][0] <= 0.8
            or (len(candidates) > 1 and candidates[0][0] - candidates[1][0] <= 0.04)
        ):
            raise ValueError(
                f"{CITY}: cannot match an official title on page {table[0]}: {title}"
            )
        _, key = candidates[0]
        if totals[key] != score:
            raise ValueError(
                f"{CITY}: ballot points differ from the official score for {title}"
            )
        matches[key] = (title, cost, score, selected)
    if (
        len(matches) != len(official)
        or len(matches) != len(totals)
        or len(matches) != 331
    ):
        raise ValueError(
            f"{CITY}: the official project list and ballots do not reconcile"
        )
    if sum(row[3] for row in matches.values()) != 123:
        raise ValueError(
            f"{CITY}: official winner count differs from the announced result"
        )
    return matches


def read_budgets(path):
    budgets = {}
    for row in read_html(path).select("tr"):
        cells = [text(cell) for cell in row.find_all("td", recursive=False)]
        if len(cells) != 4 or "zł" not in cells[1] or cells[0] == "Suma":
            continue
        district = normalized_key(cells[0])
        budgets[REGULAR, district] = money(cells[1])
        budgets[GREEN, district] = money(cells[2])
    if len(budgets) != 70:
        raise ValueError(f"{CITY}: expected 35 district budgets for each program")
    budgets[REGULAR, normalized_key(CITYWIDE)] = money("4218613,98")
    budgets[GREEN, normalized_key(CITYWIDE)] = money("1852368,42")
    return budgets


def make_pool(program, area, budgets):
    if program not in (REGULAR, GREEN) or (
        area != CITYWIDE and not area.startswith("Dzielnicowy - ")
    ):
        raise ValueError(f"{CITY}: unknown budget pool {program} {area}")
    district = area.removeprefix("Dzielnicowy - ") if area != CITYWIDE else ""
    budget_area = "Środmieście" if district == "Śródmieście" else district or CITYWIDE
    budget = budgets[program, normalized_key(budget_area)]
    subunit = " | ".join(
        filter(None, (district, "Green Budget" if program == GREEN else ""))
    )
    level = "District" if district else "Municipal"
    description = f"{level} PB in {CITY}" + (f", {subunit}" if subunit else "")
    vote_type = "cumulative" if district and program == REGULAR else "choose-1"
    threshold = (100 if program == REGULAR else None) if district else 200
    rule = "greedy" if threshold is None else "greedy-threshold"
    return Pool(budget, vote_type, rule, description, subunit, district, threshold)


def process(source, output):
    totals, selections, metadata = read_ballots(source / "Gdansk-2027-glosy.xlsx")
    matches = reconcile(read_official_results(source / "gdansk-reference.pdf"), totals)
    budgets = read_budgets(source / "gdansk-budgets.html")
    projects, pools, by_source = {}, {}, {}
    for index, (
        (program, area, source_title),
        (title, cost, score, selected),
    ) in enumerate(sorted(matches.items()), 1):
        name = f"{program} {area}"
        if name not in pools:
            pools[name] = make_pool(program, area, budgets)
        has_points = pools[name].vote_type == "cumulative"
        key = str(index)
        projects[key] = Project(
            " ".join(title.split()),
            name,
            cost,
            None if has_points else score,
            selected,
            score if has_points else None,
        )
        by_source[program, area, source_title] = key

    grouped = defaultdict(lambda: defaultdict(list))
    for voter, ballot in selections.items():
        for source_key, points in ballot.items():
            key = by_source[source_key]
            grouped[projects[key].pool][voter].append((key, points))
    write_election(
        output,
        CITY,
        14,
        ("07.09.2026", "21.09.2026"),
        projects,
        grouped,
        pools,
        metadata,
    )

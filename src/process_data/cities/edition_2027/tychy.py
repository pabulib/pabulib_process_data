import csv
import re
from collections import defaultdict
from io import TextIOWrapper
from zipfile import ZipFile

from process_data.cities.edition_2027.common import (
    Pool,
    Project,
    count,
    money,
    read_html,
    text,
    write_election,
)


CITY = "Tychy"
CITYWIDE = "Ogólnomiejskie"
CITYWIDE_COMMENT = (
    "The city increased the citywide budget from 1,550,000 PLN to 2,511,134 PLN "
    "using unspent district funds. The cost of project XIII/26 is the voting "
    "report estimate of 500,000 PLN. The final funding list gives 500,789 PLN."
)
# The official voting report uses shorter region labels than the budget table.
BUDGET_LABELS = {
    "Czułów Zwierzyniec (część zachodnia)": "Czułów, Zwierzyniec (z.)",
    "Wartogłowiec, Zwierzyniec (część wschodnia)": "Wartogłowiec, Zwierzyniec (w.)",
    "Paprocany,P,O1,T1, W (część wschodnia)": (
        "Paprocany, os. P, O, T1, W (Paulina, Olga (O1), Teresa (T1), Weronika - wschód)"
    ),
    "Osiedle A": "os. A (Anna)",
    "Osiedle B": "os. B (Barbara)",
    "Osiedle C": "os. C (Celina)",
    "Osiedla D, G": "os. D, G (Dorota, Genowefa)",
    "Osiedle E": "os. E (Ewa)",
    "Osiedle F, Zawiść": "os. F (Felicja), Zawiść",
    "Osiedla H, Ł": "os. H, Ł (Honorata, Łucja)",
    "Osiedla K, L, Cztery Pory Roku": "os. K, L (Karolina, Lucyna), Cztery Pory Roku",
    "Osiedla M, U": "os. M, U (Magdalena, Urszula)",
    "Osiedla N, O": "os. N, O (Natalia, Olga)",
    "Osiedle R": "os. R (Regina)",
    "Osiedla T, W (część zachodnia)": "os. T, W (część zachodnia)",
    "Osiedla Z, Z1": "os. Z (Zuzanna), Z1",
}
DISPLAY_LABELS = {
    "Paprocany,P,O1,T1, W (część wschodnia)": "Paprocany, P, O1, T1, W (część wschodnia)",
    "Czułów Zwierzyniec (część zachodnia)": "Czułów, Zwierzyniec (część zachodnia)",
}


def read_results(path):
    projects = {}
    for row in read_html(path).select("tr"):
        cells = [text(cell) for cell in row.find_all("td", recursive=False)]
        if len(cells) < 4 or not re.fullmatch(r"XIII/\d+", cells[-4]):
            continue
        key, title, cost, votes = cells[-4:]
        if key in projects:
            raise ValueError(f"{path.name}: duplicate project {key}")
        pool = cells[0] if len(cells) == 5 else CITYWIDE
        projects[key] = (title, pool, money(cost), count(votes))
    return projects


def read_budgets(path):
    budgets = {}
    for row in read_html(path).select("table.rt_table_projekty tbody tr"):
        cells = [text(cell) for cell in row.find_all("td", recursive=False)]
        if len(cells) == 5:
            budgets[cells[1]] = money(cells[3])
    if len(budgets) != 24:
        raise ValueError(f"{CITY}: expected 24 regional budgets")
    return budgets


def process(source, output):
    report = read_results(source / "tychy-results.html")
    winners = read_results(source / "tychy-winners.html")
    budgets = read_budgets(source / "tychy-budgets.html")
    if len(report) != 151 or len(winners) != 90 or not winners.keys() <= report.keys():
        raise ValueError(f"{CITY}: unexpected number of projects or winners")

    projects = {}
    for key, (title, region, cost, votes) in report.items():
        if key in winners:
            _, _, funding_cost, funding_votes = winners[key]
            known_cost_change = key == "XIII/26" and (cost, funding_cost) == (
                500_000,
                500_789,
            )
            if votes != funding_votes or (
                cost != funding_cost and not known_cost_change
            ):
                raise ValueError(
                    f"{CITY}: voting report and funding decision differ for {key}"
                )
        projects[key] = Project(title, region, cost, votes, int(key in winners))

    grouped = defaultdict(lambda: defaultdict(list))
    path = source / "glosowanie_na_bo_2027_wszystkie_glosy.csv.zip"
    with ZipFile(path) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(names) != 1:
            raise ValueError(f"{path.name}: expected one ballot CSV")
        with archive.open(names[0]) as raw, TextIOWrapper(
            raw, encoding="utf-8-sig"
        ) as stream:
            for row in csv.DictReader(stream, delimiter=";"):
                voter = row["numer_glosu"].strip()
                key = row["numer_projektu"].strip()
                grouped[projects[key].pool][voter].append((key, 1))

    pools = {
        CITYWIDE: Pool(
            2_511_134,
            "approval",
            "greedy-threshold",
            f"Municipal PB in {CITY}",
            threshold=150,
            comment=CITYWIDE_COMMENT,
        ),
    }
    for region in grouped.keys() - {CITYWIDE}:
        subunit = DISPLAY_LABELS.get(region, region)
        budget = budgets[BUDGET_LABELS.get(region, region)]
        pools[region] = Pool(
            budget,
            "approval",
            "greedy-threshold",
            f"Local PB in {CITY}, {subunit}",
            subunit=subunit,
            threshold=30,
        )
    write_election(
        output, CITY, 13, ("15.09.2026", "30.09.2026"), projects, grouped, pools
    )

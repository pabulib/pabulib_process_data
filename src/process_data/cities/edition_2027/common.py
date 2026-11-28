import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from bs4 import BeautifulSoup

from helpers.utilities import remove_accents_from_str


@dataclass(frozen=True)
class Project:
    name: str
    pool: str
    cost: Decimal
    votes: int | None
    selected: int
    score: int | None = None

    @property
    def support(self) -> int:
        return self.score if self.score is not None else self.votes


@dataclass(frozen=True)
class Pool:
    budget: Decimal | int
    vote_type: str
    rule: str
    description: str
    subunit: str = ""
    district: str = ""
    threshold: int | None = None
    comment: str = ""


def read_html(path: Path) -> BeautifulSoup:
    return BeautifulSoup(path.read_bytes(), "html.parser", from_encoding="utf-8")


def text(element) -> str:
    return " ".join(element.get_text().split())


def money(value) -> Decimal:
    return Decimal(re.sub(r"[^\d,.]", "", str(value)).replace(",", "."))


def count(value) -> int:
    return int("".join(char for char in str(value) if char.isdecimal()))


def official_results(path: Path) -> dict:
    results = {}
    for row in read_html(path).select("div.result-row"):
        key = text(row.select_one(".project_nr")).rstrip(".")
        if key in results:
            raise ValueError(f"{path.name}: duplicate project {key}")
        price = row.select_one(".price")
        results[key] = (
            count(text(row.select_one(".votes"))),
            int("win" in row.get("class", [])),
            money(text(price)) if price else None,
        )
    return results


def greedy(projects: dict[str, Project], budget, threshold: int = 0) -> set[str]:
    chosen = set()
    order = sorted(
        projects,
        key=lambda key: (projects[key].support, projects[key].cost),
        reverse=True,
    )
    for key in order:
        project = projects[key]
        if project.support >= threshold and project.cost <= budget:
            chosen.add(key)
            budget -= project.cost
    return chosen


def filename(city: str, subunit: str) -> str:
    name = "_".join(filter(None, ("Poland", city, "2027", subunit)))
    ascii_name = remove_accents_from_str(name)
    return re.sub(r"[^A-Za-z0-9_.-]", "", "_".join(ascii_name.split())) + ".pb"


def write_election(
    output: Path,
    city: str,
    edition: int,
    dates: tuple[str, str],
    projects: dict[str, Project],
    ballots_by_pool: dict,
    pools: dict[str, Pool],
    voter_metadata: dict | None = None,
) -> None:
    projects_by_pool = defaultdict(dict)
    for key, project in projects.items():
        projects_by_pool[project.pool][key] = project
    if (
        projects_by_pool.keys() != pools.keys()
        or ballots_by_pool.keys() != pools.keys()
    ):
        raise ValueError(f"{city}: inconsistent project, ballot and budget pools")

    voters = (
        voter_metadata
        if voter_metadata is not None
        else dict.fromkeys(
            voter for ballots in ballots_by_pool.values() for voter in ballots
        )
    )
    voter_ids = {voter: index for index, voter in enumerate(voters, 1)}
    voter_fields = list(next(iter(voter_metadata.values()))) if voter_metadata else []
    names = set()
    for key, pool_projects in sorted(projects_by_pool.items()):
        pool = pools[key]
        ballots = ballots_by_pool[key]
        counts = Counter()
        scores = Counter()
        for vote in ballots.values():
            identifiers = {project for project, _ in vote}
            if len(identifiers) != len(vote):
                raise ValueError(f"{city}, {key}: repeated project on a ballot")
            counts.update(identifiers)
            for project, points in vote:
                scores[project] += points
        if counts.keys() - pool_projects.keys():
            raise ValueError(
                f"{city}, {key}: ballot contains a project outside its pool"
            )
        for identifier, project in pool_projects.items():
            if project.votes is not None and counts[identifier] != project.votes:
                raise ValueError(f"{city}, {key}: vote count mismatch for {identifier}")
            if project.score is not None and scores[identifier] != project.score:
                raise ValueError(f"{city}, {key}: score mismatch for {identifier}")

        winners = {identifier for identifier, p in pool_projects.items() if p.selected}
        if pool.rule in {"greedy", "greedy-threshold"} and winners != greedy(
            pool_projects, pool.budget, pool.threshold or 0
        ):
            raise ValueError(
                f"{city}, {key}: greedy result differs from the official winners"
            )

        name = filename(city, pool.subunit)
        if name.casefold() in names or (output / name).exists():
            raise ValueError(f"{city}: duplicate output filename {name}")
        names.add(name.casefold())
        _write_file(
            output / name,
            city,
            edition,
            dates,
            pool,
            pool_projects,
            ballots,
            voter_ids,
            voter_metadata,
            voter_fields,
        )


def _write_file(
    path,
    city,
    edition,
    dates,
    pool,
    projects,
    ballots,
    voter_ids,
    voter_metadata,
    voter_fields,
):
    uses_points = pool.vote_type in {"ordinal", "cumulative"}
    meta = {"description": pool.description, "country": "Poland", "unit": city}
    if pool.district:
        meta["district"] = pool.district
    if pool.subunit:
        meta["subunit"] = pool.subunit
    meta.update(
        instance=2027,
        num_projects=len(projects),
        num_votes=len(ballots),
        budget=pool.budget,
        vote_type=pool.vote_type,
        rule=pool.rule,
        date_begin=dates[0],
        date_end=dates[1],
        min_length=1,
    )
    if pool.vote_type == "cumulative":
        meta.update(min_points=1, max_points=5, min_sum_points=1, max_sum_points=5)
    else:
        meta["max_length"] = {"choose-1": 1, "approval": 2, "ordinal": 4}[
            pool.vote_type
        ]
    if pool.threshold is not None:
        meta["min_project_score_threshold"] = pool.threshold
    meta.update(edition=edition, language="pl", currency="PLN")
    if (
        pool.threshold is None
        and all(p.selected == 1 for p in projects.values())
        and (sum(p.cost for p in projects.values()) <= pool.budget)
    ):
        meta["fully_funded"] = 1
    if pool.comment:
        meta["comment"] = f"#1: {pool.comment}"

    project_fields = ["cost"]
    if all(p.votes is not None for p in projects.values()):
        project_fields.append("votes")
    if uses_points:
        project_fields.append("score")
    project_fields.extend(("name", "selected"))
    vote_fields = ["voter_id", "vote"] + (["points"] if uses_points else [])
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter=";", lineterminator="\n")
        writer.writerows(
            (
                ["META"],
                ["key", "value"],
                *meta.items(),
                ["PROJECTS"],
                ["project_id", *project_fields],
            )
        )
        for identifier, project in projects.items():
            writer.writerow(
                [identifier, *(getattr(project, f) for f in project_fields)]
            )
        writer.writerows((["VOTES"], [*vote_fields, *voter_fields]))
        for voter, marked in ballots.items():
            vote = sorted(marked, key=lambda pair: -pair[1]) if uses_points else marked
            row = [voter_ids[voter], ",".join(identifier for identifier, _ in vote)]
            if uses_points:
                row.append(",".join(str(points) for _, points in vote))
            row.extend(voter_metadata[voter][field] for field in voter_fields)
            writer.writerow(row)

from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory


DATA_DIRECTORIES = {
    "bielsko_biala": "Bielsko_Biala",
    "gdansk": "Gdansk",
    "ruda_slaska": "Ruda_Slaska",
    "tychy": "Tychy",
}


def process_city(city: str, data_dir: Path, output_dir: Path) -> None:
    source = data_dir / DATA_DIRECTORIES[city] / "2027" / "raw"
    process = import_module(f"{__name__}.{city}").process
    output_dir.mkdir(parents=True, exist_ok=True)
    # Publish the output files locally only after the full edition reconciles.
    with TemporaryDirectory(dir=output_dir) as temporary:
        staged = Path(temporary)
        process(source, staged)
        for path in staged.glob("*.pb"):
            path.replace(output_dir / path.name)

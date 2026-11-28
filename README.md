# Pabulib

Pabulib is an open <b>PA</b>rticipatory <b>BU</b>dgeting <b>LIB</b>rary. Project collects the participatory budgeting data from all over the world. In a [companion paper](http://pabulib.org/format) we have introduced universal .pb data format in which we store all the files.

http://pabulib.org

<br>

### <b>NOTE</b>
This repository is still in "work in progress" mode: at the beginnig we wrote the code just for ourselves. Now we need to beautify this to make it understandable and usable for everyone. We will do it, just give us some time :) Till then we think that even in such not-perfect format it could be useful for someone. If something is unclear just contact us! <pabulib@uj.edu.pl>

Authors

<br>


## Usage
<br>

### Environment
```
python -m venv venv
pip install -r requirements.txt
```

### Checker

NOTE: The checker is currently in deployment/testing mode. If there are changes in Checker repo (which happens quite often), you must reinstall it to apply the latest updates.

To install the checker:

```bash
pip install pabulib-checker
```

To update to the latest version:

```bash
pip install --upgrade pabulib-checker
```


### Process the data (from csv, excel, pdf):
```
1. add data to data/<city> directory
2. add all needed scritps to process_data/cities/<city>
    settings.py and budgets.py are obligatory, please check `cities/a_city_template` dir as a reference
3. run the process. Choose year and the city in the script and run it:
    start_process.py
```

### Gdańsk, Tychy, Bielsko-Biała and Ruda Śląska 2027

Use `year = 2027` for these editions, which were voted on in 2026. The regular
`src/start_process.py` entry point uses the edition-specific importers and
writes the `.pb` files to `src/output`. You can also invoke the importer from
the repository root without editing the entry point.

```bash
PYTHONPATH=src python -c 'from process_data.run_it import run_it; run_it(2027, "Gdańsk")'
```

Keep the municipal exports and the saved 2027 results pages in the following
local directories. Git ignores these inputs.

| Directory | Input files |
| --- | --- |
| `src/data/Gdansk/2027/raw` | `Gdansk-2027-glosy.xlsx`, `gdansk-reference.pdf` (presentation attached to the [official results](https://media.gdansk.pl/komunikaty/877356/wyniki-glosowania-w-ramach-budzetu-obywatelskiego-2027)), and `gdansk-budgets.html` ([district budgets](https://www.gdansk.pl/budzet-obywatelski/Kwoty-BO-2027-r,a,305711)) |
| `src/data/Tychy/2027/raw` | `glosowanie_na_bo_2027_wszystkie_glosy.csv.zip`, `tychy-results.html` ([voting report](https://razemtychy.pl/budzet-obywatelski/aktualnosci-budzet-obywatelski/5727-raport-z-glosowania-na-projekty-bo-2027)), `tychy-winners.html` ([funding decisions](https://razemtychy.pl/budzet-obywatelski/aktualnosci-budzet-obywatelski/5728-projekty-wybrane-do-realizacji-w-2027-roku)), and `tychy-budgets.html` ([regional budgets](https://razemtychy.pl/budzet-obywatelski/punkty-konsultacyjne-wraz-z-ich-zasiegiem)) |
| `src/data/Bielsko_Biala/2027/raw` | `raport_2026_11_16.xlsx`, `glosy_2026_11_16.xlsx`, and `bielsko.html` ([official results](https://obywatelskibb.pl/wyniki)) |
| `src/data/Ruda_Slaska/2027/raw` | `UJ_wyniki sumaryczne_2027.xlsx`, `UJ_głosy_2026.xlsx`, and `ruda.html` ([official results](https://rudaslaska.budzetobywatelski.pl/wyniki)) |

The importers take official project totals and outcomes from the results
sources and verify them against the anonymized ballot exports before writing
the final files.

### Dual-source data policy

Some cities send two separate sources at once:

- a projects sheet with official totals per project,
- a votes sheet with anonymized ballots.

If these two sources disagree, do not silently replace the project-level totals
with values recomputed from the ballots. The default interpretation should be:

- `PROJECTS` follows the official projects/results source,
- `VOTES` follows the anonymized ballots source,
- any mismatch between the two should remain visible and be documented.

If a city really requires recomputing project totals from ballots, make that an
explicit city-level decision in `settings.py` or a custom city pipeline.

### Example processing run
To better understand how the pipeline works, you can use the provided example template. This example processes a fictional city (a_city_template) for the year 2025 and generates .pb files based on example data:

just run
```
python start_process_template.py
```

and see the results in `output` directory!

### Check if output .pb files are correct
```
1. set in params path to .pb files you want to check:
    to check all files in output directory:
        "files_in_output_dir": "*"
    or in provided absolute path:
        "files_in_absolute_dir": "/*" (remember about `*` to match all files)
2. run output checks:
    python run_output_checks.py
```

### Modify .pb files: for example to count votes or to change columns order
```
modify_pb_files.py
```
if `self.modified` is changed to `True`, new file will be saved in `output/cleaned` directory.

### Visualize, play with data:
```
src/analytics/test.ipynb
```

## SSH client: list and upload pb files

Convenient CLI to interact with the remote PB files server and Admin uploads. First, install deps (once):

```bash
pip install -r requirements.txt
```

Then use the Click CLI:

```bash
# List remote files (both published and archived)
python src/ssh_client/click_cli.py list

# Upload all .pb files produced locally (from src/output)
python src/ssh_client/click_cli.py upload-all

# Upload a specific file or a whole directory
python src/ssh_client/click_cli.py upload path/to/file.pb
python src/ssh_client/click_cli.py upload path/to/dir

# Upload multiple paths (files or glob patterns)
python src/ssh_client/click_cli.py upload-paths path/to/*.pb other/file.pb

# Upload all .pb files from multiple directories
python src/ssh_client/click_cli.py upload-dirs src/output another/dir
```

Tip: set SSH connection details in `.env` (or use `--host` to reference an entry in `~/.ssh/config`). For Admin uploads, set `SSH_DOCKER_CONTAINER` so the Admin UI can see the uploaded files inside the container.

## Upload .pb files to the admin waiting room

If you want a simple script like `start_process.py` / `run_output_checks.py`, use:

```bash
python src/upload_to_waiting_room.py
```

By default it uploads all `.pb` files from `src/output` into the same container tmp directory that powers `/admin/upload` on the server. This is only the waiting room: files are not ingested into the main library until you click `Upload` in the admin panel.

You can edit the constants at the top of `src/upload_to_waiting_room.py` to:

- limit the filename pattern,
- point to a custom absolute glob,
- choose an SSH config host,
- enable overwrite.

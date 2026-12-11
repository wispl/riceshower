# RiceShower

Data Science project. This takes data from [https://www.jbis.jp/](jbis) and [https://en.netkeiba.com/](netkeiba) to create a model capable of predicting an AEI-like score given parameters like win rate, generation, and G1, G2, G3 wins, and parent AEI of a horse.

## Installing

Dependencies are listed in requirements, you may use the following line to install them
```python
python -m pip install -r requirements.txt
# then activate the venv, instructions depend on your platform
```
This will download aiolimiter, aiohttp, bs4, and black (formatter).

## Running

### Data Collection 

The data collection has already been done and is current stored under `data/`. Ideally, you should use the data as is, since it is possible to get ratelimited from either sites if you are unlucky (you may tweak the ratelimiter parameters in `src/session.py` if that happens). 

1. Change directory to project root
2. Run `python src/netkeiba.py` to retrieve data from netkeiba, which gets created
   as a sqlite database, note that this will take about 3-4 hours. 
3. Run `python src/jbis.py` to retrieve AEI data from jbis which is inserted into
   the database. It is possible that jbis will ratelimit you, instead, jbis
   provides a bulk csv export option which was used and can be seen under
   `data/*.csv`, run `src/jbis-csv.py` to read them into the database

## Architecture

A sqlite database is employed for scraping to avoid file lock contention issues which slows down performance. This helps eliminate the main bottleneck when using asyncio + aiohttp for webscraping, which is writing the data back to the file. Using asyncio allows the program to quickly the parse the 35,000+ observations (as of writing this readme).

```mermaid
flowchart LR
    A[netkeiba] -->|parsed| B["netkeiba.py"] 
    C[JBIS] -->|parsed| D["jbis.py"]
    C[JBIS] -->|csv export| G["jbis-csv.py"]
    B --> F[("horses.db")]
    D --> F
    G --> F
    F --> H["FinalAnalysis.ipynb"]
```

A explanation of each file is given below

- `scripts/initdb.py`: convert csv to sqlite db (do not use this)
- `src/netkeiba.py`: scrapes netkeiba and writes to `data/horses.db`
- `src/jbis.py`: scrapes jbis and writes to `data/horses.db`
- `src/jbis-csv`: reads from the csv files in `data` and then writes to `data/horses.db`
- `src/db.py`: used by the other files to create the database and add and update it
- `src/session.py`: used by the other files to make throttled requests
- `FinalAnalysis.ipynb`: uses `data/horses.db` to run the models

Flake.nix is for nix users, otherwise you may use requirements.txt and venv.

## FinalAnalysis notebook

The output (all relevant tables, graphs, and print statements) of the entire notebook is already in the FinalAnalysis notebook. Download horses.db and FinalAnalysis.ipnyb if you would like to run the code yourself. Change path if sqlite connect command cannot find horses.db. Ignore the large block of warnings after the multilayer perceptron regression code (this is an issue I addressed in the report).

# Video
https://youtu.be/PhGupOUm0gQ

## References and Credits

- https://www.jbis.jp/: dataset
- https://en.netkeiba.com/: dataset

## Contributions

- sp2615 (Sarah Peak): EDA, model analysis, and data cleaning (contained in FinalAnalysis.ipynb)
- wispl (Ivan Zhang iz80): scraper and data collection

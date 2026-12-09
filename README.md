# RiceShower

Data Science project. This takes data from [https://www.jbis.jp/](jbis) and [https://en.netkeiba.com/](netkeiba) to create a model capable of predicting an AEI-like score given parameters like win rate, generation, and G1, G2, G3 wins, and parent AEI of a horse.

## Running

1. Run `python netkeiba.py` to retrieve data from netkeiba, which gets created
   as a sqlite database
2. Run `python jbis.py` to retrieve AEI data from jbis which is inserted into
   the database. It is possible that jbis will ratelimit you, so another script
   is provided to process the bulk csv files obtained from jbis

## Architecture

A sqlite database is employed for scraping to avoid file lock contention issues which slows down performance. This helps eliminate the main bottleneck when using asyncio + aiohttp for webscraping, which is writing the data back to the file. Using asyncio allows the program to quickly the parse the 35,000+ observations (as of writing this readme).

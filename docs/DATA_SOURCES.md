# Where every table comes from

Every row is from a published source. None are invented, and where the source has a gap,
the table has an empty value. Each government link opens the official list of fields, with
the government's own definition of each column.

| Table | Rows | Source |
| --- | --- | --- |
| `flights` | 7,001,619 | [BTS on-time performance](https://www.transtats.bts.gov/Tables.asp?QO_VQ=EFD), 2025 |
| `airlines` | 14 | Airlines in that file, named from the BTS carrier list |
| `airports` | 352 | Airports in that file, with positions from [OurAirports](https://ourairports.com/data/) |
| `aircraft` | 6,133 | Tail numbers in that file, matched to the [FAA registry](https://www.faa.gov/licenses_certificates/aircraft_certification/aircraft_registry/releasable_aircraft_download) |
| `airport_weather` | 114,732 | [NOAA GHCN-Daily](https://registry.opendata.aws/noaa-ghcn/), nearest station to each airport |
| `segment_traffic` | 571,262 | [T-100 Segment, all carriers](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FMG), 2025 |
| `market_traffic` | 327,441 | [T-100 Market, all carriers](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FMF), 2025 |
| `ticket_fares` | 15,747,448 | [DB1B Market](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FHK), a 10% ticket sample, January to June 2025 |
| `fuel_use` | 628 | [Form 41, Schedule P-12(a)](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FMH), 2025 |
| `income_statements` | 398 | [Form 41, Schedule P-1.2](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FMI), 2025 |
| `operating_expenses` | 386 | [Form 41, Schedule P-6](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FME), 2025 |
| `aircraft_operating_costs` | 2,400 | [Form 41, Schedule P-5.2](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FMK), 2025 |
| `balance_sheets` | 209 | [Form 41, Schedule B-1](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=FKM), 2025 |
| `employees_monthly` | 664 | [Form 41, Schedule P-1(a)](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=GEF), 2025 |
| `employees_by_job` | 97 | [Form 41, Schedule P-10](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=GDF), 2025 |
| `fleet_inventory` | 8,147 | [Form 41, Schedule B-43](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=GEH), 2025 |
| `baggage_reports` | 216 | [Mishandled baggage, 14 CFR 234.6](https://transtats.bts.gov/Fields.asp?gnoyr_VQ=GGD), 2025 |
| `carriers` | 301 | Airlines in the T-100, Form 41 and baggage files, with the BTS names for each size group |
| `airport_directory` | 2,104 | Airports in the T-100 files, with the BTS list of metropolitan areas |
| `aircraft_types` | 177 | BTS list of aircraft types, for the types in the files above |
| `runways` | 878 | [OurAirports](https://ourairports.com/data/), for the airports in `airports` |

BTS is the US Bureau of Transportation Statistics.

## What was changed

- Unused columns are left out, and codes were tidied so tables join. For example, Allegiant
  leaves the "N" off its tail numbers in `flights`, so it is put back.
- Weather is converted to millimetres, degrees Celsius and metres per second. Readings that
  failed NOAA's own checks are left out.
- Owner names and addresses in the FAA registry are dropped.
- `RENAMED_AIRPORTS` in `scripts/build_seeds.py` gives West Palm Beach the code and name it
  had in 2025.

The exact steps are in `scripts/build_seeds.py`, `scripts/build_report_seeds.py` and
`scripts/load_database.py`.

## What to know before trusting an answer

- **Ticket prices stop in June 2025.** The government replaced this survey with a new one
  after that, so there are no prices for the second half of the year.
- **Hawaiian has no rows in `fleet_inventory`.** It is missing from the 2025 file.
- **Regional airlines show little or no fuel in `fuel_use`.** It records who bought the
  fuel. `aircraft_operating_costs` records who burned it.
- **The government corrects past reports.** Results here match the files as they were
  downloaded on December 24, 2026. The flight and ticket files are checked against saved
  fingerprints, and the rest are saved in `data/seed/`.

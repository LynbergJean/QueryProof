"""Build the government-report tables in data/seed/ from their public sources.

    python scripts/build_report_seeds.py

You normally don't need this: the results are committed. The government corrects
past reports from time to time, so saving them once keeps eval results comparable.

Most of these reports have no fixed download address. The site builds each file
from a web form, so this script fills in that form: every field, one year, all
regions. Columns keep the government's own names in lower case, so any number can
be looked up at the source. The only changes to the data are:

  - unique_carrier is called carrier_code, as in the other tables
  - unused columns are left out
  - in fleet_inventory, the aircraft type code is split into type and configuration,
    dates lose their empty time of day, and status letters are all upper case
"""

import csv
import gzip
import html
import http.cookiejar
import io
import re
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from build_seeds import RAW, RENAMED_AIRPORTS, SEED
from download_flights import download

YEAR = 2025
SITE = "https://transtats.bts.gov/"

# Our table: the code that names the report on the site, and the columns to keep.
REPORTS = {
    "segment_traffic": (
        "FMG",
        "unique_carrier region data_source class year month origin dest aircraft_type "
        "aircraft_config departures_scheduled departures_performed payload seats passengers "
        "freight mail distance ramp_to_ramp air_time",
    ),
    "market_traffic": (
        "FMF",
        "unique_carrier region data_source class year month origin dest passengers freight mail "
        "distance",
    ),
    "fuel_use": (
        "FMH",
        "unique_carrier year month sdomt_gallons sint_gallons ts_gallons tn_gallons tdomt_gallons "
        "tint_gallons total_gallons sdomt_cost sint_cost ts_cost tn_cost tdomt_cost tint_cost "
        "total_cost",
    ),
    "income_statements": (
        "FMI",
        "unique_carrier region year quarter trans_rev_pax mail prop_freight prop_bag charter_pax "
        "charter_prop res_cancel_fees misc_op_rev pub_svc_revenue trans_revenue op_revenues "
        "flying_ops maintenance pax_service aircft_services promotion_sales general_admin "
        "general_services deprec_amort trans_expenses op_expenses op_profit_loss "
        "interest_long_debt interest_exp_oth non_op_income income_pre_tax income_tax net_income",
    ),
    "operating_expenses": (
        "FME",
        "unique_carrier region year quarter salaries_mgt salaries_flight salaries_maint "
        "salaries_traffic salaries_other salaries benefits salaries_benefits aircraft_fuel "
        "maint_material food other_materials materials_total advertising communication insurance "
        "outside_equip commisions_pax commissions_cargo other_services services_total "
        "landing_fees rentals depreciation amortization other trans_expense op_expense",
    ),
    "aircraft_operating_costs": (
        "FMK",
        "unique_carrier region year quarter aircraft_type aircraft_config pilot_fly_ops "
        "fuel_fly_ops rental_fly_ops tot_fly_ops tot_dir_maint tot_flt_maint_memo "
        "tot_air_op_expenses total_air_hours air_days_assign air_fuels_issued",
    ),
    "balance_sheets": (
        "FKM",
        "unique_carrier region year quarter cash short_term_inv accts_receivable curr_assets "
        "flight_equip prop_equip assets long_debt_cur_mat accts_pay_trade liab_air_traffic "
        "curr_liabilities long_term_debt non_rec_liab ret_earnings sh_hld_equit_net "
        "liab_sh_hld_equity",
    ),
    "employees_monthly": ("GEF", "unique_carrier year month empfull emppart emptotal empfte"),
    "employees_by_job": (
        "GDF",
        "unique_carrier entity year general_manage pilots_copilots other_flt_pers "
        "pass_gen_svc_admin maintenance arcft_traf_handling_grp1 gen_arcft_traf_handling "
        "aircraft_control passenger_handling cargo_handling trainees_intructor statistical "
        "traffic_soliciters other transport_related total",
    ),
    "fleet_inventory": (
        "GEH",
        "unique_carrier year tail_number serial_number manufacture_year manufacturer model "
        "aircraft_type aircraft_config number_of_seats capacity_in_pounds aircraft_status "
        "operating_status acquisition_date",
    ),
    "baggage_reports": (
        "GGD",
        "unique_carrier form_type year month mishandled_baggage enplaned_baggage "
        "mishandled_wchr_sctr enplaned_wchr_sctr",
    ),
}
# Too big to keep as plain text.
COMPRESSED = {"segment_traffic", "market_traffic"}
OUR_NAMES = {"unique_carrier": "carrier_code", "class": "service_class"}

# Lists that explain the government's codes. The site scrambles their names.
LOOKUPS = {
    "aircraft_types.csv": "Y_NVePeNSg_glcR",
    "aircraft_groups.csv": "Y_NVePeNSg_Tebhc",
    "carrier_groups.csv": "Y_PNeeVRe_Tebhc_aRj",
    "city_markets.csv": "Y_PVgl_ZNeXRg_VQ",
}
RUNWAYS = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/runways.csv"

Rows = list[dict[str, str]]


def fetch_report(table: str) -> Rows:
    """Fill in the site's download form for one report and return its rows."""
    target = RAW / f"{table}_{YEAR}.zip"
    if not target.exists():
        print(f"Downloading {table}")
        page = f"{SITE}DL_SelectFields.aspx?gnoyr_VQ={REPORTS[table][0]}&QO_fu146_anzr=Nv4"
        cookies = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        browser = urllib.request.build_opener(cookies)
        form = browser.open(page, timeout=120).read().decode("utf-8", "replace")
        # The hidden fields prove to the site that the request came from its form.
        hidden = re.findall(r'name="(__\w+)"[^>]*value="([^"]*)"', form)
        answers = {name: html.unescape(value) for name, value in hidden}
        fields = re.findall(r'<input id="(\w+)" type="checkbox"', form)
        answers |= {field: "on" for field in fields if not field.startswith("chk")}
        answers |= {"cboGeography": "All", "cboYear": str(YEAR), "cboPeriod": "All"}
        answers["btnDownload"] = "Download"
        reply = browser.open(page, urllib.parse.urlencode(answers).encode(), timeout=300).read()
        if not zipfile.is_zipfile(io.BytesIO(reply)):
            raise SystemExit(f"The site did not return a file for {table}. Try again later.")
        target.write_bytes(reply)
    with zipfile.ZipFile(target) as archive, archive.open(archive.namelist()[0]) as raw:
        return list(csv.DictReader(io.TextIOWrapper(raw, "utf-8-sig")))


def fetch_list(name: str, url: str) -> Rows:
    target = RAW / name
    if not target.exists():
        print(f"Downloading {name}")
        download(url, target)
    with target.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def tidy(value: str) -> str:
    """The source writes 12 as "12.00". Drop the empty decimals."""
    value = value.strip()
    return value[:-3] if re.fullmatch(r"-?\d+\.00", value) else value


def write_seed(name: str, header: list[str], rows) -> None:
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(header)
    count = 0
    for count, row in enumerate(rows, 1):
        writer.writerow(row)
    data = text.getvalue().encode()
    if name in COMPRESSED:
        # A fixed time stamp, so the same data always gives the same file.
        (SEED / f"{name}.csv.gz").write_bytes(gzip.compress(data, mtime=0))
    else:
        (SEED / f"{name}.csv").write_bytes(data)
    print(f"  {name}: {count:,} rows")


def write_report(table: str, rows: Rows) -> None:
    source = REPORTS[table][1].split()
    if table == "fleet_inventory":
        for row in rows:
            code = row["AIRCRAFT_TYPE"]
            row["AIRCRAFT_TYPE"], row["AIRCRAFT_CONFIG"] = code[:3], code[3:]
            row["AIRCRAFT_STATUS"] = row["AIRCRAFT_STATUS"].upper()
            row["OPERATING_STATUS"] = row["OPERATING_STATUS"].upper()
            day = row["ACQUISITION_DATE"].split(" ")[0]
            row["ACQUISITION_DATE"] = (
                datetime.strptime(day, "%m/%d/%Y").date().isoformat() if day else ""
            )
    write_seed(
        table,
        [OUR_NAMES.get(name, name) for name in source],
        sorted(tuple(tidy(row[name.upper()]) for name in source) for row in rows),
    )


def write_carriers(reports: dict[str, Rows]) -> None:
    groups = {
        row["Code"]: row["Description"].split(" (")[0]
        for row in fetch_list("carrier_groups.csv", lookup_url("carrier_groups.csv"))
    }
    names, latest = {}, {}
    for rows in reports.values():
        for row in rows:
            code = row["UNIQUE_CARRIER"]
            names[code] = row.get("UNIQUE_CARRIER_NAME") or names.get(code, "")
            if row.get("CARRIER_GROUP_NEW"):
                # One airline moved group during the year. Keep the last one reported.
                when = int(row.get("MONTH") or 3 * int(row.get("QUARTER") or 0))
                latest[code] = max(latest.get(code, (0, "")), (when, row["CARRIER_GROUP_NEW"]))
    write_seed(
        "carriers",
        ["carrier_code", "carrier_name", "carrier_group", "carrier_group_name"],
        [(c, names[c].strip(), latest[c][1], groups[latest[c][1]]) for c in sorted(names)],
    )


def write_airport_directory(traffic: list[Rows]) -> None:
    markets = {
        row["Code"]: row["Description"]
        for row in fetch_list("city_markets.csv", lookup_url("city_markets.csv"))
    }
    airports = {}
    for rows in traffic:
        for row in rows:
            for end in ("ORIGIN", "DEST"):
                fields = ("CITY_NAME", "STATE_ABR", "COUNTRY", "COUNTRY_NAME", "CITY_MARKET_ID")
                airports[row[end]] = tuple(row[f"{end}_{field}"] for field in fields)
    write_seed(
        "airport_directory",
        ["airport_code", "city_name", "state_abr", "country", "country_name",
         "city_market_id", "city_market_name"],
        [(code, *airports[code], markets[airports[code][-1]]) for code in sorted(airports)],
    )


def write_aircraft_types(reports: list[Rows]) -> None:
    names = {
        row["Code"]: row["Description"]
        for row in fetch_list("aircraft_types.csv", lookup_url("aircraft_types.csv"))
    }
    groups = {
        row["Code"]: row["Description"]
        for row in fetch_list("aircraft_groups.csv", lookup_url("aircraft_groups.csv"))
    }
    used, group_of = set(), {}
    for rows in reports:
        for row in rows:
            used.add(row["AIRCRAFT_TYPE"][:3])
            if "AIRCRAFT_GROUP" in row:
                group_of[row["AIRCRAFT_TYPE"]] = row["AIRCRAFT_GROUP"]
    write_seed(
        "aircraft_types",
        ["aircraft_type", "type_name", "aircraft_group", "aircraft_group_name"],
        [(t, names[t], group_of.get(t, ""), groups.get(group_of.get(t), "")) for t in sorted(used)],
    )


def write_runways() -> None:
    """Runways of the airports in the flight data, from OurAirports."""
    with (SEED / "airports.csv").open(newline="") as file:
        ours = {row["airport_code"] for row in csv.DictReader(file)}
    current = {RENAMED_AIRPORTS.get(code, (code,))[0]: code for code in ours}
    with (RAW / "airports.csv").open(encoding="utf-8", newline="") as file:
        code_of = {
            row["id"]: current[row["iata_code"]]
            for row in csv.DictReader(file)
            if row["iata_code"] in current and row["type"] != "closed"
        }
    write_seed(
        "runways",
        ["airport_code", "runway", "length_ft", "width_ft", "surface", "lighted", "closed"],
        sorted(
            (code_of[r["airport_ref"]], "/".join(filter(None, (r["le_ident"], r["he_ident"]))),
             r["length_ft"], r["width_ft"], r["surface"], r["lighted"], r["closed"])
            for r in fetch_list("runways.csv", RUNWAYS)
            if r["airport_ref"] in code_of
        ),
    )


def lookup_url(name: str) -> str:
    return f"{SITE}Download_Lookup.asp?Y11x72={LOOKUPS[name]}"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        reports = dict(zip(REPORTS, pool.map(fetch_report, REPORTS), strict=True))
    write_carriers(reports)
    write_airport_directory([reports["segment_traffic"], reports["market_traffic"]])
    write_aircraft_types(
        [reports[t] for t in ("segment_traffic", "aircraft_operating_costs", "fleet_inventory")]
    )
    write_runways()
    for table, rows in reports.items():
        write_report(table, rows)


if __name__ == "__main__":
    main()

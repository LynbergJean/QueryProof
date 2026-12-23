-- The QueryProof data model: one large fact table (flights) and four small
-- tables that describe it. Column names in flights follow the source file from
-- the US Bureau of Transportation Statistics, because the agent has to cope
-- with a database it did not design.

create table airlines (
  carrier_code  varchar2(3)   constraint airlines_pk primary key,
  airline_name  varchar2(100) not null
);

create table airports (
  airport_code  varchar2(3)   constraint airports_pk primary key,
  airport_name  varchar2(120),
  city          varchar2(80)  not null,
  state_code    varchar2(2),
  state_name    varchar2(50),
  latitude      number(9,6),
  longitude     number(9,6),
  elevation_ft  number(6)
);

create table aircraft (
  tail_number        varchar2(6)  constraint aircraft_pk primary key,
  manufacturer       varchar2(30),
  model              varchar2(20),
  year_built         number(4),
  engine_count       number(2),
  seat_count         number(3),
  in_faa_registry    number(1)    not null
    constraint aircraft_in_registry_ck check (in_faa_registry in (0, 1))
);

create table airport_weather (
  airport_code     varchar2(3) not null
    constraint airport_weather_airport_fk references airports,
  weather_date     date        not null,
  station_id       varchar2(11) not null,
  precip_mm        number(6,1),
  snowfall_mm      number(6,1),
  snow_depth_mm    number(6,1),
  temp_max_c       number(4,1),
  temp_min_c       number(4,1),
  avg_wind_mps     number(4,1),
  constraint airport_weather_pk primary key (airport_code, weather_date)
);

create table flights (
  flight_id            number(12)  generated always as identity
    constraint flights_pk primary key,
  flight_date          date        not null,
  carrier_code         varchar2(3) not null constraint flights_airline_fk references airlines,
  flight_number        number(5)   not null,
  tail_number          varchar2(6) constraint flights_aircraft_fk references aircraft,
  origin               varchar2(3) not null constraint flights_origin_fk references airports,
  dest                 varchar2(3) not null constraint flights_dest_fk references airports,
  crs_dep_time         number(4),
  dep_time             number(4),
  dep_delay            number(5),
  taxi_out             number(4),
  taxi_in              number(4),
  crs_arr_time         number(4),
  arr_time             number(4),
  arr_delay            number(5),
  cancelled            number(1)   not null constraint flights_cancelled_ck check (cancelled in (0, 1)),
  cancellation_code    varchar2(1),
  diverted             number(1)   not null constraint flights_diverted_ck check (diverted in (0, 1)),
  crs_elapsed_time     number(5),
  actual_elapsed_time  number(5),
  air_time             number(5),
  distance             number(5)   not null,
  carrier_delay        number(5),
  weather_delay        number(5),
  nas_delay            number(5),
  security_delay       number(5),
  late_aircraft_delay  number(5)
);

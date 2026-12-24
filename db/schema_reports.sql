-- Sixteen more tables, from the reports airlines file with the US government.
-- They join to the first five by airline code, airport code and tail number.
-- Column names follow the government's files, so they are often terse, and units
-- differ between tables. semantic/reports.yaml says what each one means.

create table carriers (
  carrier_code        varchar2(5)   constraint carriers_pk primary key,
  carrier_name        varchar2(100) not null,
  carrier_group       number(1)     not null,
  carrier_group_name  varchar2(60)  not null
);

create table airport_directory (
  airport_code      varchar2(3)  constraint airport_directory_pk primary key,
  city_name         varchar2(60) not null,
  state_abr         varchar2(2),
  country           varchar2(2)  not null,
  country_name      varchar2(60) not null,
  city_market_id    number(5)    not null,
  city_market_name  varchar2(80) not null
);

create table aircraft_types (
  aircraft_type        varchar2(3)  constraint aircraft_types_pk primary key,
  type_name            varchar2(200) not null,
  aircraft_group       number(1),
  aircraft_group_name  varchar2(80)
);

create table runways (
  airport_code  varchar2(3)  not null constraint runways_airport_fk references airports,
  runway        varchar2(12) not null,
  length_ft     number(5),
  width_ft      number(5),
  surface       varchar2(40),
  lighted       number(1)    not null,
  closed        number(1)    not null
);

create table segment_traffic (
  carrier_code          varchar2(5) not null constraint segment_carrier_fk references carriers,
  region                varchar2(1) not null,
  data_source           varchar2(2) not null,
  service_class         varchar2(1) not null,
  year                  number(4)   not null,
  month                 number(2)   not null,
  origin                varchar2(3) not null constraint segment_origin_fk references airport_directory,
  dest                  varchar2(3) not null constraint segment_dest_fk references airport_directory,
  aircraft_type         varchar2(3) not null constraint segment_type_fk references aircraft_types,
  aircraft_config       number(1)   not null,
  departures_scheduled  number(6),
  departures_performed  number(6),
  payload               number(12),
  seats                 number(8),
  passengers            number(8),
  freight               number(12),
  mail                  number(12),
  distance              number(5),
  ramp_to_ramp          number(8),
  air_time              number(8)
);

create table market_traffic (
  carrier_code   varchar2(5) not null constraint market_carrier_fk references carriers,
  region         varchar2(1) not null,
  data_source    varchar2(2) not null,
  service_class  varchar2(1) not null,
  year           number(4)   not null,
  month          number(2)   not null,
  origin         varchar2(3) not null constraint market_origin_fk references airport_directory,
  dest           varchar2(3) not null constraint market_dest_fk references airport_directory,
  passengers     number(8),
  freight        number(12),
  mail           number(12),
  distance       number(5)
);

create table ticket_fares (
  market_id          number(16)   not null,
  itinerary_id       number(16)   not null,
  year               number(4)    not null,
  quarter            number(1)    not null,
  origin             varchar2(3)  not null constraint fares_origin_fk references airport_directory,
  dest               varchar2(3)  not null constraint fares_dest_fk references airport_directory,
  airport_group      varchar2(40) not null,
  ticketing_carrier  varchar2(3)  not null,
  operating_carrier  varchar2(3)  not null,
  op_carrier_group   varchar2(40) not null,
  market_coupons     number(2)    not null,
  passengers         number(4)    not null,
  market_fare        number(9,2)  not null,
  bulk_fare          number(1)    not null,
  market_miles_flown number(5),
  nonstop_miles      number(5)
);

create table fuel_use (
  carrier_code   varchar2(5) not null constraint fuel_carrier_fk references carriers,
  year           number(4)   not null,
  month          number(2)   not null,
  sdomt_gallons  number(12),
  sint_gallons   number(12),
  ts_gallons     number(12),
  tn_gallons     number(12),
  tdomt_gallons  number(12),
  tint_gallons   number(12),
  total_gallons  number(12),
  sdomt_cost     number(12),
  sint_cost      number(12),
  ts_cost        number(12),
  tn_cost        number(12),
  tdomt_cost     number(12),
  tint_cost      number(12),
  total_cost     number(12),
  constraint fuel_use_pk primary key (carrier_code, year, month)
);

create table income_statements (
  carrier_code        varchar2(5) not null constraint income_carrier_fk references carriers,
  region              varchar2(1) not null,
  year                number(4)   not null,
  quarter             number(1)   not null,
  trans_rev_pax       number(12,2),
  mail                number(12,2),
  prop_freight        number(12,2),
  prop_bag            number(12,2),
  charter_pax         number(12,2),
  charter_prop        number(12,2),
  res_cancel_fees     number(12,2),
  misc_op_rev         number(12,2),
  pub_svc_revenue     number(12,2),
  trans_revenue       number(12,2),
  op_revenues         number(12,2),
  flying_ops          number(12,2),
  maintenance         number(12,2),
  pax_service         number(12,2),
  aircft_services     number(12,2),
  promotion_sales     number(12,2),
  general_admin       number(12,2),
  general_services    number(12,2),
  deprec_amort        number(12,2),
  trans_expenses      number(12,2),
  op_expenses         number(12,2),
  op_profit_loss      number(12,2),
  interest_long_debt  number(12,2),
  interest_exp_oth    number(12,2),
  non_op_income       number(12,2),
  income_pre_tax      number(12,2),
  income_tax          number(12,2),
  net_income          number(12,2),
  constraint income_statements_pk primary key (carrier_code, region, year, quarter)
);

create table operating_expenses (
  carrier_code       varchar2(5) not null constraint expenses_carrier_fk references carriers,
  region             varchar2(1) not null,
  year               number(4)   not null,
  quarter            number(1)   not null,
  salaries_mgt       number(12,2),
  salaries_flight    number(12,2),
  salaries_maint     number(12,2),
  salaries_traffic   number(12,2),
  salaries_other     number(12,2),
  salaries           number(12,2),
  benefits           number(12,2),
  salaries_benefits  number(12,2),
  aircraft_fuel      number(12,2),
  maint_material     number(12,2),
  food               number(12,2),
  other_materials    number(12,2),
  materials_total    number(12,2),
  advertising        number(12,2),
  communication      number(12,2),
  insurance          number(12,2),
  outside_equip      number(12,2),
  commisions_pax     number(12,2),
  commissions_cargo  number(12,2),
  other_services     number(12,2),
  services_total     number(12,2),
  landing_fees       number(12,2),
  rentals            number(12,2),
  depreciation       number(12,2),
  amortization       number(12,2),
  other              number(12,2),
  trans_expense      number(12,2),
  op_expense         number(12,2),
  constraint operating_expenses_pk primary key (carrier_code, region, year, quarter)
);

create table aircraft_operating_costs (
  carrier_code         varchar2(5) not null constraint costs_carrier_fk references carriers,
  region               varchar2(1) not null,
  year                 number(4)   not null,
  quarter              number(1)   not null,
  aircraft_type        varchar2(3) not null constraint costs_type_fk references aircraft_types,
  aircraft_config      number(1)   not null,
  pilot_fly_ops        number(12,2),
  fuel_fly_ops         number(12,2),
  rental_fly_ops       number(12,2),
  tot_fly_ops          number(12,2),
  tot_dir_maint        number(12,2),
  tot_flt_maint_memo   number(12,2),
  tot_air_op_expenses  number(12,2),
  total_air_hours      number(12,2),
  air_days_assign      number(12,2),
  air_fuels_issued     number(12,2),
  constraint aircraft_operating_costs_pk
    primary key (carrier_code, region, year, quarter, aircraft_type, aircraft_config)
);

create table balance_sheets (
  carrier_code        varchar2(5) not null constraint balance_carrier_fk references carriers,
  region              varchar2(1) not null,
  year                number(4)   not null,
  quarter             number(1)   not null,
  cash                number(14,2),
  short_term_inv      number(14,2),
  accts_receivable    number(14,2),
  curr_assets         number(14,2),
  flight_equip        number(14,2),
  prop_equip          number(14,2),
  assets              number(14,2),
  long_debt_cur_mat   number(14,2),
  accts_pay_trade     number(14,2),
  liab_air_traffic    number(14,2),
  curr_liabilities    number(14,2),
  long_term_debt      number(14,2),
  non_rec_liab        number(14,2),
  ret_earnings        number(14,2),
  sh_hld_equit_net    number(14,2),
  liab_sh_hld_equity  number(14,2),
  constraint balance_sheets_pk primary key (carrier_code, region, year, quarter)
);

create table employees_monthly (
  carrier_code  varchar2(5) not null constraint employees_carrier_fk references carriers,
  year          number(4)   not null,
  month         number(2)   not null,
  empfull       number(7),
  emppart       number(7),
  emptotal      number(7),
  empfte        number(7),
  constraint employees_monthly_pk primary key (carrier_code, year, month)
);

create table employees_by_job (
  carrier_code              varchar2(5) not null constraint jobs_carrier_fk references carriers,
  entity                    varchar2(1) not null,
  year                      number(4)   not null,
  general_manage            number(7),
  pilots_copilots           number(7),
  other_flt_pers            number(7),
  pass_gen_svc_admin        number(7),
  maintenance               number(7),
  arcft_traf_handling_grp1  number(7),
  gen_arcft_traf_handling   number(7),
  aircraft_control          number(7),
  passenger_handling        number(7),
  cargo_handling            number(7),
  trainees_intructor        number(7),
  statistical               number(7),
  traffic_soliciters        number(7),
  other                     number(7),
  transport_related         number(7),
  total                     number(7),
  constraint employees_by_job_pk primary key (carrier_code, entity, year)
);

create table fleet_inventory (
  carrier_code        varchar2(5)  not null constraint fleet_carrier_fk references carriers,
  year                number(4)    not null,
  tail_number         varchar2(10) not null,
  serial_number       varchar2(20),
  manufacture_year    number(4),
  manufacturer        varchar2(60),
  model               varchar2(60),
  aircraft_type       varchar2(3)  constraint fleet_type_fk references aircraft_types,
  aircraft_config     number(1),
  number_of_seats     number(4),
  capacity_in_pounds  number(8),
  aircraft_status     varchar2(1),
  operating_status    varchar2(1),
  acquisition_date    date,
  constraint fleet_inventory_pk primary key (carrier_code, year, tail_number)
);

create table baggage_reports (
  carrier_code          varchar2(5) not null constraint baggage_carrier_fk references carriers,
  form_type             varchar2(6) not null,
  year                  number(4)   not null,
  month                 number(2)   not null,
  mishandled_baggage    number(9),
  enplaned_baggage      number(9),
  mishandled_wchr_sctr  number(7),
  enplaned_wchr_sctr    number(7),
  constraint baggage_reports_pk primary key (carrier_code, form_type, year, month)
);

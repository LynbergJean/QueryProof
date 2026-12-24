create index flights_date_ix     on flights (flight_date);
create index flights_origin_ix   on flights (origin, flight_date);
create index flights_dest_ix     on flights (dest, flight_date);
create index flights_carrier_ix  on flights (carrier_code, flight_date);
create index flights_tail_ix     on flights (tail_number, flight_date);

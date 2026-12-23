-- Built after the load, because filling an indexed table is much slower.
-- Each index matches a common question: by day, by airport, by airline, by plane.

create index flights_date_ix     on flights (flight_date);
create index flights_origin_ix   on flights (origin, flight_date);
create index flights_dest_ix     on flights (dest, flight_date);
create index flights_carrier_ix  on flights (carrier_code, flight_date);
create index flights_tail_ix     on flights (tail_number, flight_date);

-- -- drop view data.v_roi_reservation_flat cascade;
-- drop table if exists data.roi_reservation_daily_flat;

-- create table data.roi_reservation_daily_flat as
-- select
--     s.file_record_id,
--     s.property_id,
--     s.reservation_id,
--     case
--         when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
--         then (s.parsed_values ->> 'day_offset')::integer
--         else null
--     end as day_offset,

--     max(s.reservation_stage_id) as reservation_stage_id,
--     max(s.reservation_row_hash) as reservation_row_hash,
--     max(s.source_system_code) as source_system_code,
--     max(s.file_name) as file_name,
--     max(s.property_code) as property_code,
--     max(s.snapshot_date) as snapshot_date,
--     max(s.sequence_no) as sequence_no,

--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'resv_daily_el_seq', '') end) as resv_daily_el_seq,
--     -- max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'resv_daily_el_seq', '') end) as market_resv_daily_el_seq,

--     max(case
--         when s.detail_type in ('RDEN_ACCOUNTS', 'RDE_MARKET_CHANNEL')
--          and nullif(s.parsed_values ->> 'reservation_date', '') is not null
--         then (s.parsed_values ->> 'reservation_date')::date
--     end) as reservation_date,

--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'company', '') end) as company,
--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'company_id', '') end) as company_id,
--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'travel_agent', '') end) as travel_agent,
--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'travel_agent_code', '') end) as travel_agent_code,
--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'industry_code', '') end) as industry_code,
--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'source', '') end) as source,
--     max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'source_code', '') end) as source_code,

--     max(case when s.detail_type = 'RDEN_CODES' then nullif(s.parsed_values ->> 'rate_code', '') end) as rate_code,
--     max(case when s.detail_type = 'RDEN_CODES' then nullif(s.parsed_values ->> 'currency_code', '') end) as currency_code,
--     max(case
--         when s.detail_type = 'RDEN_CODES'
--          and nullif(s.parsed_values ->> 'adults', '') ~ '^-?[0-9]+$'
--         then (s.parsed_values ->> 'adults')::integer
--     end) as adults,
--     max(case
--         when s.detail_type = 'RDEN_CODES'
--          and nullif(s.parsed_values ->> 'children', '') ~ '^-?[0-9]+$'
--         then (s.parsed_values ->> 'children')::integer
--     end) as children,
--     max(case
--         when s.detail_type = 'RDEN_CODES'
--          and nullif(s.parsed_values ->> 'share_amount', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'share_amount')::numeric
--     end) as share_amount,

--     max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'allotment_header_id', '') end) as allotment_header_id,
--     max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'market_code', '') end) as market_code,
--     max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'origin_of_booking', '') end) as origin_of_booking,

--     max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room', '') end) as room,
--     max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room_category', '') end) as room_category,
--     max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'booked_room_category', '') end) as booked_room_category,
--     max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room_class', '') end) as room_class,
--     max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'day_use_yn', '') end) as day_use_yn,
--     max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'due_out_yn', '') end) as due_out_yn,
--     max(case
--         when s.detail_type = 'RDE_CATEGORIES'
--          and nullif(s.parsed_values ->> 'rate_amount', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'rate_amount')::numeric
--     end) as rate_amount,

--     -- max(case when s.detail_type = 'RDEN_ACCOUNTS' then s.id end) as accounts_daily_stage_id,
--     -- max(case when s.detail_type = 'RDEN_CODES' then s.id end) as codes_daily_stage_id,
--     -- max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then s.id end) as market_daily_stage_id,
--     -- max(case when s.detail_type = 'RDE_CATEGORIES' then s.id end) as categories_daily_stage_id,

--     -- max(case when s.detail_type = 'RDEN_ACCOUNTS' then s.raw_record end) as accounts_raw_record,
--     -- max(case when s.detail_type = 'RDEN_CODES' then s.raw_record end) as codes_raw_record,
--     -- max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then s.raw_record end) as market_raw_record,
--     -- max(case when s.detail_type = 'RDE_CATEGORIES' then s.raw_record end) as categories_raw_record,

--     -- max(case when s.detail_type = 'RDEN_ACCOUNTS' then s.row_hash end) as accounts_row_hash,
--     -- max(case when s.detail_type = 'RDEN_CODES' then s.row_hash end) as codes_row_hash,
--     -- max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then s.row_hash end) as market_row_hash,
--     -- max(case when s.detail_type = 'RDE_CATEGORIES' then s.row_hash end) as categories_row_hash,

--     -- max(case when s.detail_type = 'RDEN_ACCOUNTS' then s.created_at end) as accounts_created_at,
--     -- max(case when s.detail_type = 'RDEN_CODES' then s.created_at end) as codes_created_at,
--     -- max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then s.created_at end) as market_created_at,
--     -- max(case when s.detail_type = 'RDE_CATEGORIES' then s.created_at end) as categories_created_at

-- from data.roi_reservation_daily_stage s
-- where s.detail_type in ('RDEN_ACCOUNTS', 'RDEN_CODES', 'RDE_MARKET_CHANNEL', 'RDE_CATEGORIES')
-- group by
--     s.file_record_id,
--     s.property_id,
--     s.reservation_id,
--     case
--         when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
--         then (s.parsed_values ->> 'day_offset')::integer
--         else null
--     end;



-- drop table if exists data.roi_reservation_daily_revenue_flat;

-- create table data.roi_reservation_daily_revenue_flat as
-- with base as (
--     select
--         s.id,
--         s.file_record_id,
--         s.property_id,
--         s.reservation_stage_id,
--         s.reservation_row_hash,
--         s.source_system_code,
--         s.file_name,
--         s.property_code,
--         s.snapshot_date,
--         s.reservation_id,
--         s.sequence_no,
--         s.detail_type,
--         s.raw_record,
--         s.row_hash,
--         s.created_at,
--         case
--             when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'day_offset')::integer
--             else null
--         end as day_offset,
--         case
--             when nullif(s.parsed_values ->> 'business_date', '') is not null
--             then (s.parsed_values ->> 'business_date')::date
--             else null
--         end as business_date,
--         s.parsed_values
--     from data.roi_reservation_daily_stage s
--     where s.detail_type in (
--         'RES_STAT_1','RES_STAT_2','RES_STAT_3',
--         'RES_SUMMARY_1','RES_SUMMARY_2','RES_SUMMARY_3'
--     )
-- ),
-- stacked as (
--     select *
--     from base
--     where detail_type in ('RES_STAT_1','RES_STAT_2','RES_STAT_3')
--       and business_date is not null
--       and business_date < snapshot_date

--     union all

--     select *
--     from base
--     where detail_type in ('RES_SUMMARY_1','RES_SUMMARY_2','RES_SUMMARY_3')
--       and business_date is not null
--       and business_date >= snapshot_date
-- )
-- select
--     s.file_record_id,
--     s.property_id,
--     s.reservation_id,
--     s.day_offset,
--     max(s.reservation_stage_id) as reservation_stage_id,
--     max(s.reservation_row_hash) as reservation_row_hash,
--     max(s.source_system_code) as source_system_code,
--     max(s.file_name) as file_name,
--     max(s.property_code) as property_code,
--     max(s.snapshot_date) as snapshot_date,
--     max(s.sequence_no) as sequence_no,
--     max(s.business_date) as reservation_date,

--     case
--         when max(case when s.detail_type like 'RES_STAT_%' then 1 else 0 end) = 1 then 'RES_STAT'
--         when max(case when s.detail_type like 'RES_SUMMARY_%' then 1 else 0 end) = 1 then 'RES_SUMMARY'
--         else null
--     end as revenue_source,

--     max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') then nullif(s.parsed_values ->> 'allotment_header_id', '') end) as allotment_header_id,

--     max(case
--         when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--          and nullif(s.parsed_values ->> 'arr_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'arr_rooms')::numeric
--     end) as arr_rooms,

--     max(case
--         when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--          and nullif(s.parsed_values ->> 'dep_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'dep_rooms')::numeric
--     end) as dep_rooms,

--     max(case
--         when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--          and nullif(s.parsed_values ->> 'adults', '') ~ '^-?[0-9]+$'
--         then (s.parsed_values ->> 'adults')::integer
--     end) as adults,

--     max(case
--         when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--          and nullif(s.parsed_values ->> 'children', '') ~ '^-?[0-9]+$'
--         then (s.parsed_values ->> 'children')::integer
--     end) as children,

--     max(case
--         when s.detail_type = 'RES_STAT_1'
--         and nullif(s.parsed_values ->> 'nights', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'nights')::numeric
--         when s.detail_type = 'RES_SUMMARY_1'
--         and nullif(s.parsed_values ->> 'no_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'no_rooms')::numeric
--     end) as nights,

--     max(case
--         when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--          and nullif(s.parsed_values ->> 'single_occupancy', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'single_occupancy')::numeric
--     end) as single_occupancy,

--     max(case
--         when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--          and nullif(s.parsed_values ->> 'room_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'room_revenue')::numeric
--     end) as room_revenue,

--     max(case
--         when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--          and nullif(s.parsed_values ->> 'food_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'food_revenue')::numeric
--     end) as food_revenue,

--     max(case
--         when s.detail_type = 'RES_STAT_2'
--          and nullif(s.parsed_values ->> 'other_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'other_revenue')::numeric
--         when s.detail_type = 'RES_SUMMARY_2'
--          and nullif(s.parsed_values ->> 'other_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'other_revenue')::numeric
--     end) as other_revenue,

--     max(case
--         when s.detail_type = 'RES_STAT_2'
--          and nullif(s.parsed_values ->> 'non_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'non_revenue')::numeric
--         when s.detail_type = 'RES_SUMMARY_2'
--          and nullif(s.parsed_values ->> 'non_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'non_revenue')::numeric
--     end) as non_revenue,

--     max(case
--         when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--          and nullif(s.parsed_values ->> 'total_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'total_revenue')::numeric
--     end) as total_revenue,

--     max(case
--         when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--          and nullif(s.parsed_values ->> 'room_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'room_revenue_tax')::numeric
--     end) as room_revenue_tax,

--     max(case
--         when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--          and nullif(s.parsed_values ->> 'food_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'food_revenue_tax')::numeric
--     end) as food_revenue_tax,

--     max(case
--         when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--          and nullif(s.parsed_values ->> 'other_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'other_revenue_tax')::numeric
--     end) as other_revenue_tax,

--     max(case
--         when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--          and nullif(s.parsed_values ->> 'non_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'non_revenue_tax')::numeric
--     end) as non_revenue_tax,

--     max(case
--         when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--          and nullif(s.parsed_values ->> 'total_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'total_revenue_tax')::numeric
--     end) as total_revenue_tax,

--     max(case
--         when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--          and nullif(s.parsed_values ->> 'fc_room_revenue_ratio', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'fc_room_revenue_ratio')::numeric
--     end) as fc_room_revenue_ratio,

--     max(case
--         when s.detail_type = 'RES_STAT_3'
--          and nullif(s.parsed_values ->> 'day_use_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'day_use_rooms')::numeric
--         when s.detail_type = 'RES_SUMMARY_2'
--          and nullif(s.parsed_values ->> 'day_use_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'day_use_rooms')::numeric
--     end) as day_use_rooms,

--     max(case
--         when s.detail_type in ('RES_STAT_3','RES_SUMMARY_3')
--          and nullif(s.parsed_values ->> 'package_food_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'package_food_revenue')::numeric
--     end) as package_food_revenue,

--     max(case
--         when s.detail_type in ('RES_STAT_3','RES_SUMMARY_3')
--          and nullif(s.parsed_values ->> 'total_package_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'total_package_revenue')::numeric
--     end) as total_package_revenue,

--     max(case
--         when s.detail_type = 'RES_STAT_3'
--          and nullif(s.parsed_values ->> 'cancelled_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'cancelled_rooms')::numeric
--     end) as cancelled_rooms,

--     max(case
--         when s.detail_type = 'RES_STAT_3'
--          and nullif(s.parsed_values ->> 'no_show_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'no_show_rooms')::numeric
--     end) as no_show_rooms,

--     max(case
--         when s.detail_type = 'RES_STAT_3'
--          and nullif(s.parsed_values ->> 'no_of_stays', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'no_of_stays')::numeric
--     end) as no_of_stays,

--     max(case when s.detail_type = 'RES_SUMMARY_3' then nullif(s.parsed_values ->> 'booking_status', '') end) as booking_status,
--     max(case when s.detail_type = 'RES_SUMMARY_3' then nullif(s.parsed_values ->> 'block_status', '') end) as block_status,

--     max(case
--         when s.detail_type = 'RES_SUMMARY_3'
--          and nullif(s.parsed_values ->> 'remaining_block_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'remaining_block_rooms')::numeric
--     end) as remaining_block_rooms,

--     max(case
--         when s.detail_type = 'RES_SUMMARY_3'
--          and nullif(s.parsed_values ->> 'pickedup_block_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--         then (s.parsed_values ->> 'pickedup_block_rooms')::numeric
--     end) as pickedup_block_rooms


-- from stacked s
-- group by
--     s.file_record_id,
--     s.property_id,
--     s.reservation_id,
--     s.day_offset;




-- drop table if exists data.roi_reservation_daily_all_flat;

-- create table data.roi_reservation_daily_all_flat as
-- with daily_flat as (
--     select
--         s.file_record_id,
--         s.property_id,
--         s.reservation_id,
--         case
--             when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'day_offset')::integer
--             else null
--         end as day_offset,
--         max(s.reservation_stage_id) as reservation_stage_id,
--         max(s.reservation_row_hash) as reservation_row_hash,
--         max(s.source_system_code) as source_system_code,
--         max(s.file_name) as file_name,
--         max(s.property_code) as property_code,
--         max(s.snapshot_date) as snapshot_date,
--         max(s.sequence_no) as sequence_no,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'resv_daily_el_seq', '') end) as resv_daily_el_seq,
--         max(case
--             when s.detail_type in ('RDEN_ACCOUNTS', 'RDE_MARKET_CHANNEL')
--              and nullif(s.parsed_values ->> 'reservation_date', '') is not null
--             then (s.parsed_values ->> 'reservation_date')::date
--         end) as reservation_date,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'company', '') end) as company,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'company_id', '') end) as company_id,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'travel_agent', '') end) as travel_agent,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'travel_agent_code', '') end) as travel_agent_code,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'industry_code', '') end) as industry_code,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'source', '') end) as source,
--         max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'source_code', '') end) as source_code,
--         max(case when s.detail_type = 'RDEN_CODES' then nullif(s.parsed_values ->> 'rate_code', '') end) as rate_code,
--         max(case when s.detail_type = 'RDEN_CODES' then nullif(s.parsed_values ->> 'currency_code', '') end) as currency_code,
--         max(case
--             when s.detail_type = 'RDEN_CODES'
--              and nullif(s.parsed_values ->> 'adults', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'adults')::integer
--         end) as adults,
--         max(case
--             when s.detail_type = 'RDEN_CODES'
--              and nullif(s.parsed_values ->> 'children', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'children')::integer
--         end) as children,
--         max(case
--             when s.detail_type = 'RDEN_CODES'
--              and nullif(s.parsed_values ->> 'share_amount', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'share_amount')::numeric
--         end) as share_amount,
--         max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'allotment_header_id', '') end) as allotment_header_id,
--         max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'market_code', '') end) as market_code,
--         max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'origin_of_booking', '') end) as origin_of_booking,
--         max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room', '') end) as room,
--         max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room_category', '') end) as room_category,
--         max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'booked_room_category', '') end) as booked_room_category,
--         max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room_class', '') end) as room_class,
--         max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'day_use_yn', '') end) as day_use_yn,
--         max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'due_out_yn', '') end) as due_out_yn,
--         max(case
--             when s.detail_type = 'RDE_CATEGORIES'
--              and nullif(s.parsed_values ->> 'rate_amount', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'rate_amount')::numeric
--         end) as rate_amount
--     from data.roi_reservation_daily_stage s
--     where s.detail_type in ('RDEN_ACCOUNTS', 'RDEN_CODES', 'RDE_MARKET_CHANNEL', 'RDE_CATEGORIES')
--     group by
--         s.file_record_id,
--         s.property_id,
--         s.reservation_id,
--         case
--             when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'day_offset')::integer
--             else null
--         end
-- ),
-- base as (
--     select
--         s.id,
--         s.file_record_id,
--         s.property_id,
--         s.reservation_stage_id,
--         s.reservation_row_hash,
--         s.source_system_code,
--         s.file_name,
--         s.property_code,
--         s.snapshot_date,
--         s.reservation_id,
--         s.sequence_no,
--         s.detail_type,
--         case
--             when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'day_offset')::integer
--             else null
--         end as day_offset,
--         case
--             when nullif(s.parsed_values ->> 'business_date', '') is not null
--             then (s.parsed_values ->> 'business_date')::date
--             else null
--         end as business_date,
--         s.parsed_values
--     from data.roi_reservation_daily_stage s
--     where s.detail_type in (
--         'RES_STAT_1','RES_STAT_2','RES_STAT_3',
--         'RES_SUMMARY_1','RES_SUMMARY_2','RES_SUMMARY_3'
--     )
-- ),
-- stacked as (
--     select *
--     from base
--     where detail_type in ('RES_STAT_1','RES_STAT_2','RES_STAT_3')
--       and business_date is not null
--       and business_date < snapshot_date
--     union all
--     select *
--     from base
--     where detail_type in ('RES_SUMMARY_1','RES_SUMMARY_2','RES_SUMMARY_3')
--       and business_date is not null
--       and business_date >= snapshot_date
-- ),
-- revenue_flat as (
--     select
--         s.file_record_id,
--         s.property_id,
--         s.reservation_id,
--         s.day_offset,
--         max(s.reservation_stage_id) as revenue_reservation_stage_id,
--         max(s.reservation_row_hash) as revenue_reservation_row_hash,
--         max(s.source_system_code) as revenue_source_system_code,
--         max(s.file_name) as revenue_file_name,
--         max(s.property_code) as revenue_property_code,
--         max(s.snapshot_date) as revenue_snapshot_date,
--         max(s.sequence_no) as revenue_sequence_no,
--         max(s.business_date) as business_date,
--         case
--             when max(case when s.detail_type like 'RES_STAT_%' then 1 else 0 end) = 1 then 'RES_STAT'
--             when max(case when s.detail_type like 'RES_SUMMARY_%' then 1 else 0 end) = 1 then 'RES_SUMMARY'
--             else null
--         end as revenue_source,
--         max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') then nullif(s.parsed_values ->> 'allotment_header_id', '') end) as revenue_allotment_header_id,
--         max(case
--             when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--              and nullif(s.parsed_values ->> 'arr_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'arr_rooms')::numeric
--         end) as arr_rooms,
--         max(case
--             when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--              and nullif(s.parsed_values ->> 'dep_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'dep_rooms')::numeric
--         end) as dep_rooms,
--         max(case
--             when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--              and nullif(s.parsed_values ->> 'adults', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'adults')::integer
--         end) as revenue_adults,
--         max(case
--             when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--              and nullif(s.parsed_values ->> 'children', '') ~ '^-?[0-9]+$'
--             then (s.parsed_values ->> 'children')::integer
--         end) as revenue_children,
--         max(case
--             when s.detail_type = 'RES_STAT_1'
--              and nullif(s.parsed_values ->> 'nights', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'nights')::numeric
--             when s.detail_type = 'RES_SUMMARY_1'
--              and nullif(s.parsed_values ->> 'no_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'no_rooms')::numeric
--         end) as nights,
--         max(case
--             when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--              and nullif(s.parsed_values ->> 'single_occupancy', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'single_occupancy')::numeric
--         end) as single_occupancy,
--         max(case
--             when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--              and nullif(s.parsed_values ->> 'room_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'room_revenue')::numeric
--         end) as room_revenue,
--         max(case
--             when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1')
--              and nullif(s.parsed_values ->> 'food_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'food_revenue')::numeric
--         end) as food_revenue,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'other_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'other_revenue')::numeric
--         end) as other_revenue,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'non_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'non_revenue')::numeric
--         end) as non_revenue,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'total_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'total_revenue')::numeric
--         end) as total_revenue,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'room_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'room_revenue_tax')::numeric
--         end) as room_revenue_tax,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'food_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'food_revenue_tax')::numeric
--         end) as food_revenue_tax,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'other_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'other_revenue_tax')::numeric
--         end) as other_revenue_tax,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'non_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'non_revenue_tax')::numeric
--         end) as non_revenue_tax,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'total_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'total_revenue_tax')::numeric
--         end) as total_revenue_tax,
--         max(case
--             when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2')
--              and nullif(s.parsed_values ->> 'fc_room_revenue_ratio', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'fc_room_revenue_ratio')::numeric
--         end) as fc_room_revenue_ratio,
--         max(case
--             when s.detail_type = 'RES_STAT_3'
--              and nullif(s.parsed_values ->> 'day_use_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'day_use_rooms')::numeric
--             when s.detail_type = 'RES_SUMMARY_2'
--              and nullif(s.parsed_values ->> 'day_use_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'day_use_rooms')::numeric
--         end) as day_use_rooms,
--         max(case
--             when s.detail_type in ('RES_STAT_3','RES_SUMMARY_3')
--              and nullif(s.parsed_values ->> 'package_food_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'package_food_revenue')::numeric
--         end) as package_food_revenue,
--         max(case
--             when s.detail_type in ('RES_STAT_3','RES_SUMMARY_3')
--              and nullif(s.parsed_values ->> 'total_package_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'total_package_revenue')::numeric
--         end) as total_package_revenue,
--         max(case
--             when s.detail_type = 'RES_STAT_3'
--              and nullif(s.parsed_values ->> 'cancelled_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'cancelled_rooms')::numeric
--         end) as cancelled_rooms,
--         max(case
--             when s.detail_type = 'RES_STAT_3'
--              and nullif(s.parsed_values ->> 'no_show_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'no_show_rooms')::numeric
--         end) as no_show_rooms,
--         max(case
--             when s.detail_type = 'RES_STAT_3'
--              and nullif(s.parsed_values ->> 'no_of_stays', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'no_of_stays')::numeric
--         end) as no_of_stays,
--         max(case when s.detail_type = 'RES_SUMMARY_3' then nullif(s.parsed_values ->> 'booking_status', '') end) as booking_status,
--         max(case when s.detail_type = 'RES_SUMMARY_3' then nullif(s.parsed_values ->> 'block_status', '') end) as block_status,
--         max(case
--             when s.detail_type = 'RES_SUMMARY_3'
--              and nullif(s.parsed_values ->> 'remaining_block_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'remaining_block_rooms')::numeric
--         end) as remaining_block_rooms,
--         max(case
--             when s.detail_type = 'RES_SUMMARY_3'
--              and nullif(s.parsed_values ->> 'pickedup_block_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
--             then (s.parsed_values ->> 'pickedup_block_rooms')::numeric
--         end) as pickedup_block_rooms
--     from stacked s
--     group by
--         s.file_record_id,
--         s.property_id,
--         s.reservation_id,
--         s.day_offset
-- )
-- select
--     coalesce(d.file_record_id, r.file_record_id) as file_record_id,
--     coalesce(d.property_id, r.property_id) as property_id,
--     coalesce(d.reservation_id, r.reservation_id) as reservation_id,
--     coalesce(d.day_offset, r.day_offset) as day_offset,

--     coalesce(d.reservation_stage_id, r.revenue_reservation_stage_id) as reservation_stage_id,
--     coalesce(d.reservation_row_hash, r.revenue_reservation_row_hash) as reservation_row_hash,
--     coalesce(d.source_system_code, r.revenue_source_system_code) as source_system_code,
--     coalesce(d.file_name, r.revenue_file_name) as file_name,
--     coalesce(d.property_code, r.revenue_property_code) as property_code,
--     coalesce(d.snapshot_date, r.revenue_snapshot_date) as snapshot_date,
--     coalesce(d.sequence_no, r.revenue_sequence_no) as sequence_no,

--     d.resv_daily_el_seq,
--     d.reservation_date,
--     d.company,
--     d.company_id,
--     d.travel_agent,
--     d.travel_agent_code,
--     d.industry_code,
--     d.source,
--     d.source_code,
--     d.rate_code,
--     d.currency_code,
--     d.adults,
--     d.children,
--     d.share_amount,
--     d.allotment_header_id,
--     d.market_code,
--     d.origin_of_booking,
--     d.room,
--     d.room_category,
--     d.booked_room_category,
--     d.room_class,
--     d.day_use_yn,
--     d.due_out_yn,
--     d.rate_amount,

--     r.business_date,
--     r.revenue_source,
--     r.revenue_allotment_header_id,
--     r.arr_rooms,
--     r.dep_rooms,
--     r.revenue_adults,
--     r.revenue_children,
--     r.nights,
--     r.single_occupancy,
--     r.room_revenue,
--     r.food_revenue,
--     r.other_revenue,
--     r.non_revenue,
--     r.total_revenue,
--     r.room_revenue_tax,
--     r.food_revenue_tax,
--     r.other_revenue_tax,
--     r.non_revenue_tax,
--     r.total_revenue_tax,
--     r.fc_room_revenue_ratio,
--     r.day_use_rooms,
--     r.package_food_revenue,
--     r.total_package_revenue,
--     r.cancelled_rooms,
--     r.no_show_rooms,
--     r.no_of_stays,
--     r.booking_status,
--     r.block_status,
--     r.remaining_block_rooms,
--     r.pickedup_block_rooms
-- from daily_flat d
-- full outer join revenue_flat r
--     on r.file_record_id = d.file_record_id
--    and r.property_id = d.property_id
--    and r.reservation_id = d.reservation_id
--    and r.day_offset is not distinct from d.day_offset;


-- this is my final table TODO

drop table if exists data.roi_reservation_daily_all_flat;

create table data.roi_reservation_daily_all_flat as
with daily_flat as (
    select
        s.file_record_id,
        s.property_id,
        s.reservation_id,
        case
            when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
            then (s.parsed_values ->> 'day_offset')::integer
            else null
        end as day_offset,
        max(s.reservation_stage_id) as reservation_stage_id,
        max(s.reservation_row_hash) as reservation_row_hash,
        max(s.source_system_code) as source_system_code,
        max(s.file_name) as file_name,
        max(s.property_code) as property_code,
        max(s.snapshot_date) as snapshot_date,
        max(s.sequence_no) as sequence_no,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'resv_daily_el_seq', '') end) as resv_daily_el_seq,
        max(case
            when s.detail_type in ('RDEN_ACCOUNTS', 'RDE_MARKET_CHANNEL')
             and nullif(s.parsed_values ->> 'reservation_date', '') is not null
            then (s.parsed_values ->> 'reservation_date')::date
        end) as reservation_date,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'company', '') end) as company,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'company_id', '') end) as company_id,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'travel_agent', '') end) as travel_agent,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'travel_agent_code', '') end) as travel_agent_code,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'industry_code', '') end) as industry_code,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'source', '') end) as source,
        max(case when s.detail_type = 'RDEN_ACCOUNTS' then nullif(s.parsed_values ->> 'source_code', '') end) as source_code,
        max(case when s.detail_type = 'RDEN_CODES' then nullif(s.parsed_values ->> 'rate_code', '') end) as rate_code,
        max(case when s.detail_type = 'RDEN_CODES' then nullif(s.parsed_values ->> 'currency_code', '') end) as daily_currency_code,
        max(case
            when s.detail_type = 'RDEN_CODES'
             and nullif(s.parsed_values ->> 'adults', '') ~ '^-?[0-9]+$'
            then (s.parsed_values ->> 'adults')::integer
        end) as adults,
        max(case
            when s.detail_type = 'RDEN_CODES'
             and nullif(s.parsed_values ->> 'children', '') ~ '^-?[0-9]+$'
            then (s.parsed_values ->> 'children')::integer
        end) as children,
        max(case
            when s.detail_type = 'RDEN_CODES'
             and nullif(s.parsed_values ->> 'share_amount', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
            then (s.parsed_values ->> 'share_amount')::numeric
        end) as share_amount,
        max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'allotment_header_id', '') end) as allotment_header_id,
        max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'market_code', '') end) as market_code,
        max(case when s.detail_type = 'RDE_MARKET_CHANNEL' then nullif(s.parsed_values ->> 'origin_of_booking', '') end) as origin_of_booking,
        max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room', '') end) as room,
        max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room_category', '') end) as room_category,
        max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'booked_room_category', '') end) as booked_room_category,
        max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'room_class', '') end) as room_class,
        max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'day_use_yn', '') end) as day_use_yn,
        max(case when s.detail_type = 'RDE_CATEGORIES' then nullif(s.parsed_values ->> 'due_out_yn', '') end) as due_out_yn,
        max(case
            when s.detail_type = 'RDE_CATEGORIES'
             and nullif(s.parsed_values ->> 'rate_amount', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
            then (s.parsed_values ->> 'rate_amount')::numeric
        end) as rate_amount
    from data.roi_reservation_daily_stage s
    where s.detail_type in ('RDEN_ACCOUNTS', 'RDEN_CODES', 'RDE_MARKET_CHANNEL', 'RDE_CATEGORIES')
    group by
        s.file_record_id,
        s.property_id,
        s.reservation_id,
        case
            when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
            then (s.parsed_values ->> 'day_offset')::integer
            else null
        end
),
base as (
    select
        s.id,
        s.file_record_id,
        s.property_id,
        s.reservation_stage_id,
        s.reservation_row_hash,
        s.source_system_code,
        s.file_name,
        s.property_code,
        s.snapshot_date,
        s.reservation_id,
        s.sequence_no,
        s.detail_type,
        case
            when nullif(s.parsed_values ->> 'day_offset', '') ~ '^-?[0-9]+$'
            then (s.parsed_values ->> 'day_offset')::integer
            else null
        end as day_offset,
        case
            when nullif(s.parsed_values ->> 'business_date', '') is not null
            then (s.parsed_values ->> 'business_date')::date
            else null
        end as business_date,
        s.parsed_values
    from data.roi_reservation_daily_stage s
    where s.detail_type in (
        'RES_STAT_1','RES_STAT_2','RES_STAT_3',
        'RES_SUMMARY_1','RES_SUMMARY_2','RES_SUMMARY_3'
    )
),
stacked as (
    select *
    from base
    where detail_type in ('RES_STAT_1','RES_STAT_2','RES_STAT_3')
      and business_date is not null
      and business_date < snapshot_date

    union all

    select *
    from base
    where detail_type in ('RES_SUMMARY_1','RES_SUMMARY_2','RES_SUMMARY_3')
      and business_date is not null
      and business_date >= snapshot_date
),
revenue_flat as (
    select
        s.file_record_id,
        s.property_id,
        s.reservation_id,
        s.day_offset,
        max(s.reservation_stage_id) as reservation_stage_id,
        max(s.reservation_row_hash) as reservation_row_hash,
        max(s.source_system_code) as source_system_code,
        max(s.file_name) as file_name,
        max(s.property_code) as property_code,
        max(s.snapshot_date) as snapshot_date,
        max(s.sequence_no) as sequence_no,
        max(s.business_date) as business_date,
        case
            when max(case when s.detail_type like 'RES_STAT_%' then 1 else 0 end) = 1 then 'RES_STAT'
            when max(case when s.detail_type like 'RES_SUMMARY_%' then 1 else 0 end) = 1 then 'RES_SUMMARY'
            else null
        end as revenue_source,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') then nullif(s.parsed_values ->> 'allotment_header_id', '') end) as revenue_allotment_header_id,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') and nullif(s.parsed_values ->> 'arr_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'arr_rooms')::numeric end) as arr_rooms,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') and nullif(s.parsed_values ->> 'dep_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'dep_rooms')::numeric end) as dep_rooms,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') and nullif(s.parsed_values ->> 'adults', '') ~ '^-?[0-9]+$' then (s.parsed_values ->> 'adults')::integer end) as revenue_adults,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') and nullif(s.parsed_values ->> 'children', '') ~ '^-?[0-9]+$' then (s.parsed_values ->> 'children')::integer end) as revenue_children,
        max(case
            when s.detail_type = 'RES_STAT_1' and nullif(s.parsed_values ->> 'nights', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'nights')::numeric
            when s.detail_type = 'RES_SUMMARY_1' and nullif(s.parsed_values ->> 'no_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'no_rooms')::numeric
        end) as nights,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') and nullif(s.parsed_values ->> 'single_occupancy', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'single_occupancy')::numeric end) as single_occupancy,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') and nullif(s.parsed_values ->> 'room_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'room_revenue')::numeric end) as room_revenue,
        max(case when s.detail_type in ('RES_STAT_1','RES_SUMMARY_1') and nullif(s.parsed_values ->> 'food_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'food_revenue')::numeric end) as food_revenue,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'other_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'other_revenue')::numeric end) as other_revenue,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'non_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'non_revenue')::numeric end) as non_revenue,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'total_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'total_revenue')::numeric end) as total_revenue,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'room_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'room_revenue_tax')::numeric end) as room_revenue_tax,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'food_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'food_revenue_tax')::numeric end) as food_revenue_tax,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'other_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'other_revenue_tax')::numeric end) as other_revenue_tax,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'non_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'non_revenue_tax')::numeric end) as non_revenue_tax,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'total_revenue_tax', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'total_revenue_tax')::numeric end) as total_revenue_tax,
        max(case when s.detail_type in ('RES_STAT_2','RES_SUMMARY_2') and nullif(s.parsed_values ->> 'fc_room_revenue_ratio', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'fc_room_revenue_ratio')::numeric end) as fc_room_revenue_ratio,
        max(case
            when s.detail_type = 'RES_STAT_3' and nullif(s.parsed_values ->> 'day_use_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'day_use_rooms')::numeric
            when s.detail_type = 'RES_SUMMARY_2' and nullif(s.parsed_values ->> 'day_use_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'day_use_rooms')::numeric
        end) as day_use_rooms,
        max(case when s.detail_type in ('RES_STAT_3','RES_SUMMARY_3') and nullif(s.parsed_values ->> 'package_food_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'package_food_revenue')::numeric end) as package_food_revenue,
        max(case when s.detail_type in ('RES_STAT_3','RES_SUMMARY_3') and nullif(s.parsed_values ->> 'total_package_revenue', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'total_package_revenue')::numeric end) as total_package_revenue,
        max(case when s.detail_type = 'RES_STAT_3' and nullif(s.parsed_values ->> 'cancelled_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'cancelled_rooms')::numeric end) as cancelled_rooms,
        max(case when s.detail_type = 'RES_STAT_3' and nullif(s.parsed_values ->> 'no_show_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'no_show_rooms')::numeric end) as no_show_rooms,
        max(case when s.detail_type = 'RES_STAT_3' and nullif(s.parsed_values ->> 'no_of_stays', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'no_of_stays')::numeric end) as no_of_stays,
        max(case when s.detail_type = 'RES_SUMMARY_3' then nullif(s.parsed_values ->> 'booking_status', '') end) as booking_status,
        max(case when s.detail_type = 'RES_SUMMARY_3' then nullif(s.parsed_values ->> 'block_status', '') end) as block_status,
        max(case when s.detail_type = 'RES_SUMMARY_3' and nullif(s.parsed_values ->> 'remaining_block_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'remaining_block_rooms')::numeric end) as remaining_block_rooms,
        max(case when s.detail_type = 'RES_SUMMARY_3' and nullif(s.parsed_values ->> 'pickedup_block_rooms', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (s.parsed_values ->> 'pickedup_block_rooms')::numeric end) as pickedup_block_rooms
    from stacked s
    group by
        s.file_record_id,
        s.property_id,
        s.reservation_id,
        s.day_offset
),
merged_flat as (
    select
        coalesce(d.file_record_id, r.file_record_id) as file_record_id,
        coalesce(d.property_id, r.property_id) as property_id,
        coalesce(d.reservation_id, r.reservation_id) as reservation_id,
        coalesce(d.day_offset, r.day_offset) as day_offset,
        coalesce(d.reservation_stage_id, r.reservation_stage_id) as reservation_stage_id,
        coalesce(d.reservation_row_hash, r.reservation_row_hash) as reservation_row_hash,
        coalesce(d.source_system_code, r.source_system_code) as source_system_code,
        coalesce(d.file_name, r.file_name) as file_name,
        coalesce(d.property_code, r.property_code) as property_code,
        coalesce(d.snapshot_date, r.snapshot_date) as snapshot_date,
        coalesce(d.sequence_no, r.sequence_no) as sequence_no,
        d.resv_daily_el_seq,
        d.reservation_date,
        d.company,
        d.company_id,
        d.travel_agent,
        d.travel_agent_code,
        d.industry_code,
        d.source,
        d.source_code,
        d.rate_code,
        d.daily_currency_code,
        d.adults,
        d.children,
        d.share_amount,
        d.allotment_header_id,
        d.market_code,
        d.origin_of_booking,
        d.room,
        d.room_category,
        d.booked_room_category,
        d.room_class,
        d.day_use_yn,
        d.due_out_yn,
        d.rate_amount,
        r.business_date as revenue_business_date,
        r.revenue_source,
        r.revenue_allotment_header_id,
        r.arr_rooms,
        r.dep_rooms,
        r.revenue_adults,
        r.revenue_children,
        r.nights,
        r.single_occupancy,
        r.room_revenue,
        r.food_revenue,
        r.other_revenue,
        r.non_revenue,
        r.total_revenue,
        r.room_revenue_tax,
        r.food_revenue_tax,
        r.other_revenue_tax,
        r.non_revenue_tax,
        r.total_revenue_tax,
        r.fc_room_revenue_ratio,
        r.day_use_rooms,
        r.package_food_revenue,
        r.total_package_revenue,
        r.cancelled_rooms,
        r.no_show_rooms,
        r.no_of_stays,
        r.booking_status,
        r.block_status,
        r.remaining_block_rooms,
        r.pickedup_block_rooms
    from daily_flat d
    full outer join revenue_flat r
      on r.file_record_id = d.file_record_id
     and r.property_id = d.property_id
     and r.reservation_id = d.reservation_id
     and r.day_offset is not distinct from d.day_offset
),
reservation_clean as (
    select
        r.id as header_reservation_stage_id,
        r.file_record_id,
        r.property_id,
        r.source_system_code as header_source_system_code,
        r.file_name as header_file_name,
        r.property_code as header_property_code,
        r.snapshot_name,
        r.snapshot_date as header_snapshot_date,
        r.business_date as header_business_date,
        r.resort,
        r.currency_code,
        r.integration_id,
        r.arrival_date,
        r.status as reservation_status,
        r.reservation_id,
        nullif(r.details_json ->> 'name_id', '') as name_id,
        nullif(r.details_json ->> 'membership_id', '') as membership_id,
        case when nullif(r.details_json ->> 'business_date_created', '') is not null then (r.details_json ->> 'business_date_created')::date end as business_date_created,
        case when nullif(r.details_json ->> 'trunc_end_date', '') is not null then (r.details_json ->> 'trunc_end_date')::date end as departure_date,
        case when nullif(r.details_json ->> 'insert_date', '') is not null then (r.details_json ->> 'insert_date')::timestamp end as insert_date,
        case when nullif(r.details_json ->> 'update_date', '') is not null then (r.details_json ->> 'update_date')::timestamp end as update_date,
        case when nullif(r.details_json ->> 'cancellation_date', '') is not null then (r.details_json ->> 'cancellation_date')::timestamp end as cancellation_date,
        nullif(r.details_json ->> 'confirmation_no', '') as confirmation_no,
        nullif(r.details_json ->> 'cancellation_reason_code', '') as header_cancellation_reason_code,
        nullif(r.details_json ->> 'channel', '') as channel,
        nullif(r.details_json ->> 'country', '') as country,
        nullif(r.details_json ->> 'state', '') as state,
        nullif(r.details_json ->> 'city', '') as city,
        nullif(r.details_json ->> 'guarantee_code', '') as guarantee_code,
        nullif(r.details_json ->> 'guarantee_code_pre_ci', '') as guarantee_code_pre_ci,
        nullif(r.details_json ->> 'payment_method', '') as payment_method,
        nullif(r.details_json ->> 'purpose_of_stay', '') as purpose_of_stay,
        case when nullif(r.details_json ->> 'commission_paid', '') ~ '^-?[0-9]+(\.[0-9]+)?$' then (r.details_json ->> 'commission_paid')::numeric end as commission_paid,
        nullif(r.details_json ->> 'commission_payout_to', '') as commission_payout_to,
        nullif(r.details_json ->> 'gender', '') as gender,
        nullif(r.details_json ->> 'nationality', '') as nationality,
        nullif(r.details_json ->> 'title', '') as title,
        r.row_hash as header_row_hash,
        r.created_at as header_created_at
    from data.roi_reservation_stage r
)
select
    m.file_record_id,
    m.property_id,
    m.reservation_id,
    m.day_offset,

    coalesce(m.reservation_stage_id, h.header_reservation_stage_id) as reservation_stage_id,
    coalesce(m.source_system_code, h.header_source_system_code) as source_system_code,
    coalesce(m.file_name, h.header_file_name) as file_name,
    coalesce(m.property_code, h.header_property_code) as property_code,
    coalesce(m.snapshot_date, h.header_snapshot_date) as snapshot_date,

    h.snapshot_name,
    h.header_business_date as business_date,
    h.resort,
    h.currency_code,
    h.integration_id,
    h.arrival_date,
    h.reservation_status,
    h.name_id,
    h.membership_id,
    h.business_date_created,
    h.departure_date,
    h.insert_date,
    h.update_date,
    h.cancellation_date,
    h.confirmation_no,
    h.header_cancellation_reason_code as cancellation_reason_code,
    h.channel,
    h.country,
    h.state,
    h.city,
    h.guarantee_code,
    h.guarantee_code_pre_ci,
    h.payment_method,
    h.purpose_of_stay,
    h.commission_paid,
    h.commission_payout_to,
    h.gender,
    h.nationality,
    h.title,
    -- h.header_row_hash,
    -- h.header_created_at,
    -- m.reservation_row_hash,
    m.sequence_no,
    m.resv_daily_el_seq,
    m.reservation_date,
    m.company,
    m.company_id,
    m.travel_agent,
    m.travel_agent_code,
    m.industry_code,
    m.source,
    m.source_code,
    m.rate_code,
    m.daily_currency_code,
    m.adults,
    m.children,
    m.share_amount,
    m.allotment_header_id,
    m.market_code,
    m.origin_of_booking,
    m.room,
    m.room_category,
    m.booked_room_category,
    m.room_class,
    m.day_use_yn,
    m.due_out_yn,
    m.rate_amount,

    m.revenue_business_date,
    m.revenue_source,
    m.revenue_allotment_header_id,
    m.arr_rooms,
    m.dep_rooms,
    m.revenue_adults,
    m.revenue_children,
    m.nights,
    m.single_occupancy,
    m.room_revenue,
    m.food_revenue,
    m.other_revenue,
    m.non_revenue,
    m.total_revenue,
    m.room_revenue_tax,
    m.food_revenue_tax,
    m.other_revenue_tax,
    m.non_revenue_tax,
    m.total_revenue_tax,
    m.fc_room_revenue_ratio,
    m.day_use_rooms,
    m.package_food_revenue,
    m.total_package_revenue,
    m.cancelled_rooms,
    m.no_show_rooms,
    m.no_of_stays,
    m.booking_status,
    m.block_status,
    m.remaining_block_rooms,
    m.pickedup_block_rooms
from merged_flat m
left join reservation_clean h
  on h.file_record_id = m.file_record_id
 and h.property_id = m.property_id
 and h.reservation_id = m.reservation_id;

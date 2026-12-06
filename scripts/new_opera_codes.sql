-- New Opera codes the portal does not have yet: what "Sync codes from Database" would add.
-- Run in pgAdmin / DBeaver / psql against database opera, after the ROI loader has loaded the day.
-- ONLY while the portal's tables are in the same database as the hotel data (DB_NAME = OPERA_DB_NAME). With
-- separate databases this cross-database query cannot run: use the portal's "Sync codes from Database" instead.
-- Read-only. Each code is looked up through the (property, code) index, so it is quick.
-- Change the first WHERE to check one property, e.g.  and upper(resort) = 'DXBJV'
with props as (
    select id, upper(resort) as resort, code as property
      from portal.properties
     where is_active and coalesce(resort, '') <> ''
),
new_codes as (
    select 'segmentations' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((market_code)::text)) as code, (description)::text as name
              from config.market_codes where nullif(trim((market_code)::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_segment_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'room-types' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((coalesce(nullif(label, ''), room_category))::text)) as code, (coalesce(short_description, long_description))::text as name
              from config.room_category where nullif(trim((coalesce(nullif(label, ''), room_category))::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_room_type_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'packages' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((product)::text)) as code, (description)::text as name
              from config.resort_products where nullif(trim((product)::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_package_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'rate-codes' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((rate_code)::text)) as code, (description)::text as name
              from config.rate_header where nullif(trim((rate_code)::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_rate_code_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'origins' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((source_code)::text)) as code, (description)::text as name
              from config.origins_of_booking where nullif(trim((source_code)::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_origin_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'booking-sources' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((channel_code)::text)) as code, (description)::text as name
              from config.channel_codes where nullif(trim((channel_code)::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_booking_source_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'guest-countries' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((country_code)::text)) as code, (country_name)::text as name
              from config.country where nullif(trim((country_code)::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_guest_country_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'loyalties' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((membership_type || '-' || membership_level)::text)) as code, (description)::text as name
              from config.membership_levels where nullif(trim((membership_type || '-' || membership_level)::text), '') is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_loyalty_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'travel-agents' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((coalesce(nullif(trim(travel_agent_code), ''), 'NAME:' || upper(trim(travel_agent_name))))::text)) as code, (travel_agent_name)::text as name
              from reservation.reservation_daily where nullif(trim((coalesce(nullif(trim(travel_agent_code), ''), 'NAME:' || upper(trim(travel_agent_name))))::text), '') is not null and coalesce(nullif(trim(travel_agent_code), ''), nullif(trim(travel_agent_name), '')) is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_travel_agent_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'sources' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((coalesce(nullif(trim(source_code), ''), 'NAME:' || upper(trim(source_name))))::text)) as code, (source_name)::text as name
              from reservation.reservation_daily where nullif(trim((coalesce(nullif(trim(source_code), ''), 'NAME:' || upper(trim(source_name))))::text), '') is not null and coalesce(nullif(trim(source_code), ''), nullif(trim(source_name), '')) is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_source_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
    union all
    select 'companies' as domain, p.property, o.code, left(max(o.name), 80) as name
      from (select upper(resort) as resort, upper(trim((company_id)::text)) as code, (company_name)::text as name
              from reservation.reservation_daily where nullif(trim((company_id)::text), '') is not null and company_id is not null) o
      join props p on p.resort = o.resort
     where not exists (select 1 from settings.settings_company_details d where d.property_id = p.id and d.code = o.code)
     group by 1, 2, 3
)
select property, domain, count(*) as new_codes,
       left(string_agg(code || ' ' || coalesce(name, ''), ' | ' order by code), 300) as examples
  from new_codes
 group by property, domain
 order by property, domain;

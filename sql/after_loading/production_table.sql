select * from data.roi_reservation_daily_all_summary;


drop table if exists data.roi_reservation_daily_all_summary;

create table data.roi_reservation_daily_all_summary as
select
    file_record_id,
    property_id,
    resort,
    snapshot_date,
    reservation_date,
    reservation_status,
    rate_code,
    market_code,
    origin_of_booking,
    room_category,
    room_class,
    revenue_source,

    count(*) as row_count,
    count(distinct reservation_id) as reservation_count,

    sum(coalesce(adults, 0)) as adults,
    sum(coalesce(children, 0)) as children,

    sum(coalesce(arr_rooms, 0)) as arr_rooms,
    sum(coalesce(dep_rooms, 0)) as dep_rooms,
    sum(coalesce(revenue_adults, 0)) as revenue_adults,
    sum(coalesce(revenue_children, 0)) as revenue_children,
    sum(coalesce(nights, 0)) as nights,
    sum(coalesce(single_occupancy, 0)) as single_occupancy,

    sum(coalesce(room_revenue, 0)) as room_revenue,
    sum(coalesce(food_revenue, 0)) as food_revenue,
    sum(coalesce(other_revenue, 0)) as other_revenue,
    sum(coalesce(non_revenue, 0)) as non_revenue,
    sum(coalesce(total_revenue, 0)) as total_revenue,

    sum(coalesce(room_revenue_tax, 0)) as room_revenue_tax,
    sum(coalesce(food_revenue_tax, 0)) as food_revenue_tax,
    sum(coalesce(other_revenue_tax, 0)) as other_revenue_tax,
    sum(coalesce(non_revenue_tax, 0)) as non_revenue_tax,
    sum(coalesce(total_revenue_tax, 0)) as total_revenue_tax,

    sum(coalesce(day_use_rooms, 0)) as day_use_rooms,
    sum(coalesce(package_food_revenue, 0)) as package_food_revenue,
    sum(coalesce(total_package_revenue, 0)) as total_package_revenue,
    sum(coalesce(cancelled_rooms, 0)) as cancelled_rooms,
    sum(coalesce(no_show_rooms, 0)) as no_show_rooms,
    sum(coalesce(no_of_stays, 0)) as no_of_stays

from data.roi_reservation_daily_all_flat
group by
    file_record_id,
    property_id,
    resort,
    snapshot_date,
    reservation_date,
    reservation_status,
    rate_code,
    market_code,
    origin_of_booking,
    room_category,
    room_class,
    revenue_source;
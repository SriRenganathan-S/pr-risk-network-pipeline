with date_spine as (
    {{ date_spine() }}
)

select
    row_number() over (order by date_day) as date_key,
    date_day,
    extract(year from date_day) as year,
    extract(month from date_day) as month,
    extract(day from date_day) as day,
    {{ day_of_week('date_day') }} as day_of_week,
    {{ day_name('date_day') }} as day_name,
    {{ month_name('date_day') }} as month_name
from date_spine

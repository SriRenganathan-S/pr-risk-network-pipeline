
  
    

  create  table "pr_risk_pipeline"."public"."dim_date__dbt_tmp"
  
  
    as
  
  (
    with date_spine as (
    select generate_series(
        '2010-01-01'::date,
        current_date + interval '1 year',
        interval '1 day'
    )::date as date_day
)

select
    row_number() over (order by date_day) as date_key,
    date_day,
    extract(year from date_day) as year,
    extract(month from date_day) as month,
    extract(day from date_day) as day,
    extract(dow from date_day) as day_of_week,
    to_char(date_day, 'Day') as day_name,
    to_char(date_day, 'Month') as month_name
from date_spine
  );
  
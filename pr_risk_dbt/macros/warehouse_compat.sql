{% macro date_spine() %}
    {% if target.type == 'postgres' %}
        select generate_series(
            '2010-01-01'::date,
            current_date + interval '1 year',
            interval '1 day'
        )::date as date_day
    {% else %}
        select explode(sequence(
            to_date('2010-01-01'),
            date_add(current_date(), 365),
            interval 1 day
        )) as date_day
    {% endif %}
{% endmacro %}

{% macro day_of_week(date_expression) %}
    {% if target.type == 'postgres' %}
        extract(dow from {{ date_expression }})
    {% else %}
        dayofweek({{ date_expression }}) - 1
    {% endif %}
{% endmacro %}

{% macro day_name(date_expression) %}
    {% if target.type == 'postgres' %}
        to_char({{ date_expression }}, 'Day')
    {% else %}
        date_format({{ date_expression }}, 'EEEE')
    {% endif %}
{% endmacro %}

{% macro month_name(date_expression) %}
    {% if target.type == 'postgres' %}
        to_char({{ date_expression }}, 'Month')
    {% else %}
        date_format({{ date_expression }}, 'MMMM')
    {% endif %}
{% endmacro %}

{% macro hours_between(end_expression, start_expression) %}
    {% if target.type == 'postgres' %}
        extract(epoch from ({{ end_expression }} - {{ start_expression }})) / 3600.0
    {% else %}
        timestampdiff(MICROSECOND, {{ start_expression }}, {{ end_expression }}) / 3600000000.0
    {% endif %}
{% endmacro %}

{% macro timestamp_utc(column_expression) %}
    {% if target.type == 'postgres' %}
        ({{ column_expression }}::timestamptz at time zone 'UTC')
    {% else %}
        to_utc_timestamp(cast({{ column_expression }} as timestamp), 'UTC')
    {% endif %}
{% endmacro %}

with all_contributors as (
    select author as login from {{ ref('stg_pull_requests') }} where author is not null
    union
    select author_login as login from {{ ref('stg_commits') }} where author_login is not null
    union
    select reviewer_login as login from {{ ref('stg_reviews') }} where reviewer_login is not null
    union
    select author as login from {{ ref('stg_issues') }} where author is not null
),

distinct_contributors as (
    select distinct login
    from all_contributors
)

select
    row_number() over (order by login) as contributor_key,
    login,
    case when login ilike '%[bot]%' then true else false end as is_bot
from distinct_contributors
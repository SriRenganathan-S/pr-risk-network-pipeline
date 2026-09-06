with repos as (
    select distinct repo
    from {{ ref('stg_pull_requests') }}
)

select
    row_number() over (order by repo) as repo_key,
    repo,
    split_part(repo, '/', 1) as repo_owner,
    split_part(repo, '/', 2) as repo_name
from repos
with pr as (
    select * from {{ ref('stg_pull_requests') }}
),

pr_details as (
    select * from {{ ref('stg_pr_details') }}
),

repo_dim as (
    select * from {{ ref('dim_repo') }}
),

contributor_dim as (
    select * from {{ ref('dim_contributor') }}
),

date_dim as (
    select * from {{ ref('dim_date') }}
)

select
    pr.repo,
    pr.pr_number,
    repo_dim.repo_key,
    contributor_dim.contributor_key as author_key,
    date_dim.date_key as created_date_key,
    pr.title,
    pr.state,
    pr.draft,
    pr.created_at,
    pr.updated_at,
    pr.closed_at,
    pr.merged_at,
    case when pr.merged_at is not null then true else false end as was_merged,
    case
        when pr.merged_at is not null
        then extract(epoch from (pr.merged_at - pr.created_at)) / 3600.0
        else null
    end as hours_to_merge,
    case
        when pr.closed_at is not null and pr.merged_at is null
        then extract(epoch from (pr.closed_at - pr.created_at)) / 3600.0
        else null
    end as hours_to_close_without_merge,
    pr_details.additions,
    pr_details.deletions,
    pr_details.changed_files,
    pr_details.total_lines_changed,
    pr_details.comments,
    pr_details.review_comments,
    pr_details.commits_count,
    pr.html_url
from pr
left join pr_details on pr.repo = pr_details.repo and pr.pr_number = pr_details.pr_number
left join repo_dim on pr.repo = repo_dim.repo
left join contributor_dim on pr.author = contributor_dim.login
left join date_dim on pr.created_at::date = date_dim.date_day
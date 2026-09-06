select
    repo,
    pr_number,
    title,
    state,
    user_login as author,
    created_at::timestamp as created_at,
    updated_at::timestamp as updated_at,
    closed_at::timestamp as closed_at,
    merged_at::timestamp as merged_at,
    draft,
    html_url
from {{ source('raw', 'raw_pull_requests') }}
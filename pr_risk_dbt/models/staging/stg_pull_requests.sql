select
    repo,
    pr_number,
    title,
    state,
    user_login as author,
    {{ timestamp_utc('created_at') }} as created_at,
    {{ timestamp_utc('updated_at') }} as updated_at,
    {{ timestamp_utc('closed_at') }} as closed_at,
    {{ timestamp_utc('merged_at') }} as merged_at,
    draft,
    html_url
from {{ source('raw', 'raw_pull_requests') }}

select
    repo,
    issue_number,
    title,
    state,
    user_login as author,
    {{ timestamp_utc('created_at') }} as created_at,
    {{ timestamp_utc('updated_at') }} as updated_at,
    {{ timestamp_utc('closed_at') }} as closed_at,
    comments,
    html_url
from {{ source('raw', 'raw_issues') }}

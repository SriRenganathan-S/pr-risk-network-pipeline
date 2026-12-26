select
    repo,
    sha,
    author_name,
    author_email,
    author_login,
    {{ timestamp_utc('commit_date') }} as commit_date,
    message,
    html_url
from {{ source('raw', 'raw_commits') }}

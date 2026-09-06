select
    repo,
    sha,
    author_name,
    author_email,
    author_login,
    commit_date::timestamp as commit_date,
    message,
    html_url
from {{ source('raw', 'raw_commits') }}
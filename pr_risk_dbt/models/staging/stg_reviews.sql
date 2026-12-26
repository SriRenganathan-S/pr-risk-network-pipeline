select
    repo,
    pr_number,
    review_id,
    reviewer_login,
    state,
    {{ timestamp_utc('submitted_at') }} as submitted_at,
    html_url
from {{ source('raw', 'raw_reviews') }}

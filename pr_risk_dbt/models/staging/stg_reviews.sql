select
    repo,
    pr_number,
    review_id,
    reviewer_login,
    state,
    submitted_at::timestamp as submitted_at,
    html_url
from {{ source('raw', 'raw_reviews') }}
select
    repo,
    pr_number,
    additions,
    deletions,
    changed_files,
    comments,
    review_comments,
    commits_count,
    (coalesce(additions, 0) + coalesce(deletions, 0)) as total_lines_changed
from {{ source('raw', 'raw_pr_details') }}
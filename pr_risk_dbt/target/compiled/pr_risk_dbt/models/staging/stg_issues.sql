select
    repo,
    issue_number,
    title,
    state,
    user_login as author,
    created_at::timestamp as created_at,
    updated_at::timestamp as updated_at,
    closed_at::timestamp as closed_at,
    comments,
    html_url
from "pr_risk_pipeline"."public"."raw_issues"
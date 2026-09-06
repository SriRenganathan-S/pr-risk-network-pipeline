
  create view "pr_risk_pipeline"."public"."stg_pull_requests__dbt_tmp"
    
    
  as (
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
from "pr_risk_pipeline"."public"."raw_pull_requests"
  );
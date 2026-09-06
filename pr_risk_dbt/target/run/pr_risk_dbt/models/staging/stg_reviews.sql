
  create view "pr_risk_pipeline"."public"."stg_reviews__dbt_tmp"
    
    
  as (
    select
    repo,
    pr_number,
    review_id,
    reviewer_login,
    state,
    submitted_at::timestamp as submitted_at,
    html_url
from "pr_risk_pipeline"."public"."raw_reviews"
  );
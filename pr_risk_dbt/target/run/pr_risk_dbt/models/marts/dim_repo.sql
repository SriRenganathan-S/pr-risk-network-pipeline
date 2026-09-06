
  
    

  create  table "pr_risk_pipeline"."public"."dim_repo__dbt_tmp"
  
  
    as
  
  (
    with repos as (
    select distinct repo
    from "pr_risk_pipeline"."public"."stg_pull_requests"
)

select
    row_number() over (order by repo) as repo_key,
    repo,
    split_part(repo, '/', 1) as repo_owner,
    split_part(repo, '/', 2) as repo_name
from repos
  );
  
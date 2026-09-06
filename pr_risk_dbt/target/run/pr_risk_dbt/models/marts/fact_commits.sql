
  
    

  create  table "pr_risk_pipeline"."public"."fact_commits__dbt_tmp"
  
  
    as
  
  (
    with commits as (
    select * from "pr_risk_pipeline"."public"."stg_commits"
),

repo_dim as (
    select * from "pr_risk_pipeline"."public"."dim_repo"
),

contributor_dim as (
    select * from "pr_risk_pipeline"."public"."dim_contributor"
),

date_dim as (
    select * from "pr_risk_pipeline"."public"."dim_date"
)

select
    commits.repo,
    commits.sha,
    repo_dim.repo_key,
    contributor_dim.contributor_key as author_key,
    date_dim.date_key as commit_date_key,
    commits.author_name,
    commits.commit_date,
    commits.message,
    commits.html_url
from commits
left join repo_dim on commits.repo = repo_dim.repo
left join contributor_dim on commits.author_login = contributor_dim.login
left join date_dim on commits.commit_date::date = date_dim.date_day
  );
  
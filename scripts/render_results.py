"""Render committed JSON evidence into README marker sections."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]; readme=root/'README.md'; metrics=json.loads((root/'ml/results/metrics.json').read_text()); network=json.loads((root/'network_analysis/results/network_summary.json').read_text())
m=metrics['models']; lines=['<!-- RESULTS_START -->','',f"- Eligible PRs: {metrics['n_prs_used']}; excluded open PRs: {metrics['excluded_open_prs']}.",f"- Test range: {metrics['test_date_range'][0]} to {metrics['test_date_range'][1]}.",'', '| Model | Accuracy | F1 | ROC-AUC | PR-AUC |','|---|---:|---:|---:|---:|']
for key,label in [('majority_baseline','Majority baseline'),('logistic_regression','Logistic regression'),('gradient_boosting','Gradient boosting'),('leaky_comparison','Leaky comparison')]: lines.append(f"| {label} | {m[key]['accuracy']:.4f} | {m[key]['f1']:.4f} | {m[key]['roc_auc']:.4f} | {m[key]['pr_auc']:.4f} |")
lines += ['', '### Network evidence','']+[f"- `{repo}`: top reviewer share {item['top_reviewer_share']:.4f}; reviewers needed for 50%: {item['reviewers_needed_for_50_percent']}." for repo,item in network.items()]+['','<!-- RESULTS_END -->']
text=readme.read_text(encoding='utf-8'); a=text.index('<!-- RESULTS_START -->'); b=text.index('<!-- RESULTS_END -->')+len('<!-- RESULTS_END -->'); readme.write_text(text[:a]+'\n'.join(lines)+text[b:],encoding='utf-8')

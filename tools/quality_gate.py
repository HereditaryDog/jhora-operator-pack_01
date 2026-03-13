from pathlib import Path; import argparse,json
ap=argparse.ArgumentParser(); ap.add_argument("--out",required=True); ap.add_argument("--readings",required=True); ap.add_argument("--write-report",required=True); a=ap.parse_args()
out_dir=Path(a.out); rd=Path(a.readings); rp=Path(a.write_report)
checks=[("chart.json",(out_dir/"chart.json").exists()),("reader_payload.md",(out_dir/"reader_payload.md").exists()),("reading_summary.md",(rd/"reading_summary.md").exists()),("reading_volume_1.md",(rd/"reading_volume_1.md").exists()),("reading_volume_2.md",(rd/"reading_volume_2.md").exists()),("reading_volume_3.md",(rd/"reading_volume_3.md").exists()),("reading_follow_up.md",(rd/"reading_follow_up.md").exists())]
passed=sum(1 for _,ok in checks if ok); total=len(checks); score=round(passed/total*100)
lines=["# E2E Acceptance Report","","- Score: **%s/100**"%score,"- Passed: **%s/%s**"%(passed,total),"","## Checks"]+[f"- {'✅' if ok else '❌'} {n}" for n,ok in checks]
rp.parent.mkdir(parents=True,exist_ok=True); rp.write_text("\n".join(lines)+"\n",encoding="utf-8")
print(json.dumps({"ok":True,"score":score,"passed":passed,"total":total,"report":str(rp)},ensure_ascii=False))

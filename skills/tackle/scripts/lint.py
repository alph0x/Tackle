"""Run the plan lint rows.

Usage, from the repository root:

    python3 -I <skill>/scripts/lint.py [--row N] <slug or docs/plans/slug>

<slug> is the workspace directory name under docs/plans/ and must match [a-z0-9][a-z0-9.-]*. The path of that
directory, relative or absolute, is read as its name when it is a direct child of docs/plans/ in the current
directory; any other path, and any path with `..`, is refused. --help prints the usage line.
references/guides/lint-spec.md specifies each row: what it checks, its pass condition and its severity.
This file holds each row's program, byte for byte, as the constant ROW_NN. A run substitutes the slug
for every <slug> in the program and runs it with `sh -c` in the current directory.

With --row N, it runs row N, passes the row's stdout and stderr through unchanged, and exits with the row's
verdict: 0 PASS, 1 FAIL, 3 WARN or 2 ERROR. A row passes with no stderr, an allowed exit (0; 0 or 1 for rows 5,
6, 11, 15 and 16), no output, and exit 1 for row 5, 0 or 1 for row 15 and 0 for any other row. Output under
those conditions is a finding: WARN for rows 8, 13, 15, 20 and 21, FAIL for any other row. Anything else is
ERROR, and a row ended by a signal ends the script with the same signal. Without --row, it runs rows 1-21 in
order, prints each row's stdout under a `row N` header line (its stderr goes to stderr), then
`lint: row N <verdict>` for every row that did not pass, and ends with `lint: K/21 rows silent`, where K counts
the rows that printed nothing. It exits 0 when every row passed, 3 when no row failed or erred but one warned,
1 otherwise, and 2 on a usage error or an invalid slug.

The programs use plain sh, grep, sed and awk only, and none of them contains the pipe character:
shell `A || B` is spelled `if A; then :; else B; fi`, an alternation in awk is spelled as summed tests,
and a table separator is `sprintf("%c",124)`. Every program starts with `LC_ALL=C; export LC_ALL;`, so it reads
bytes and gives the same result in every caller locale.
"""
import os
import re
import signal
import subprocess
import sys

ROW_01 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then for f in "$ws/log.md" "$ws/log-archive.md" "$ws/usage.md"; do if ! { [ ! -e "$f" ] && [ ! -L "$f" ]; }; then echo "migrate first: $ws is a Focused workspace on ${f##*/} (references/guides/migrate.md)"; exit 1; fi; done; for f in "$ws/plan.md" "$ws/history.md" "$ws/resource-usage.md"; do if [ ! -f "$f" ]; then echo "row1: Lite missing $f"; exit 1; fi; done; for f in "$ws/board.md" "$ws/task-board.md" "$ws/tasks" "$ws/points"; do if ! { [ ! -e "$f" ] && [ ! -L "$f" ]; }; then echo "row1: Lite has Full artifact $f"; exit 1; fi; done; if awk 'function trim(s){sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); return s} ($0 ~ /^ ? ? ?```/) + ($0 ~ /^ ? ? ?~~~/){t=trim($0); if(!match(t,/^```+/)) match(t,/^~~~+/); marker=substr(t,RSTART,RLENGTH); tail=trim(substr(t,RLENGTH+1)); if(!fence) fence=marker; else if(substr(marker,1,1)==substr(fence,1,1) && length(marker)>=length(fence) && tail=="") fence=""; next} !fence && ((($0 " ") ~ /^ ? ? ?##[[:space:]]+5[.] Point decomposition[[:space:]]/) + (($0 " ") ~ /^ ? ? ?##[[:space:]]+5[.] Task decomposition[[:space:]]/)){print "row1: Lite has Full Task decomposition"; bad=1} END{if(bad) exit 1}' docs/plans/<slug>/plan.md; then :; else exit $?; fi; fi; set --; for f in docs/plans/<slug>/*.md docs/plans/<slug>/*/*.md; do case "$f" in docs/plans/<slug>/legacy-*/*) continue;; esac; if ! { [ ! -e "$f" ] && [ ! -L "$f" ]; }; then set -- "$@" "$f"; fi; done; if [ "$#" -eq 0 ]; then echo "row1: missing workspace files"; exit 1; fi; awk 'BEGIN{f=0} /^```/{f=!f; next} !f && /[{][{]/{print FILENAME ":" FNR ": " $0}' "$@"'''
ROW_02 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; ag="$ws/AGENTS.md"; if [ -f "$ag" ] && [ ! -L "$ag" ]; then :; else ag=/dev/null; fi
if decl=$(awk -v agents="$ag" '
function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n}
function trim(s){sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); return s}
function declare(use,name,path){ if (name ~ /^[a-z0-9][a-z0-9-]*$/ && substr(path,1,11)=="docs/plans/" && substr(path,12) ~ /^[a-z0-9][a-z0-9-]*$/) printf "%s:%s:%s ", use, name, substr(path,12) }
BEGIN { pipe=sprintf("%c",124)
  while ((got=(getline line < agents)) > 0) {
    out=""; rest=line
    while (1) {
      if (incomment) { p=index(rest,"-->"); if (p==0) break; rest=substr(rest,p+3); incomment=0; continue }
      p=index(rest,"<!--"); if (p==0) { out=out rest; break }
      out=out substr(rest,1,p - 1); rest=substr(rest,p + 4); incomment=1 }
    if (incomment) continue
    t=trim(out); if (substr(t,1,3)=="```") { fence=!fence; continue } if (fence) continue
    # b: what the skipped-dependency check reads. a: what every other sibling check reads.
    if (out ~ /^## /) insib=(out ~ /^## Sibling workspaces/)
    else if (insib && substr(out,1,1)==pipe) { table_cells(out,cell); path=trim(cell[3]); gsub(/`/,"",path); declare("b",trim(cell[2]),path) }
    if (!seen && t=="## Sibling workspaces") { section=1; seen=1; continue }
    if (substr(out,1,3)=="## ") { section=0; continue }
    if (!section) continue
    if (!(substr(t,1,1)==pipe && substr(t,length(t),1)==pipe && length(t)>1)) continue
    n=table_cells(t,cell); name=trim(cell[2]); path=trim(cell[3])
    if (!hdr) { if (n==5 && name=="Sibling" && path=="Path" && trim(cell[4])=="Relation") hdr=1; continue }
    if (n!=5) continue
    sub(/^`+/,"",path); sub(/`+$/,"",path); declare("a",name,trim(path)) }
  if (got<0) { print "row2: cannot read " agents > "/dev/stderr"; exit 2 } }'); then :; else exit $?; fi
for tackle_sib in $decl; do tackle_sf="docs/plans/${tackle_sib##*:}"; for tackle_lq in "$tackle_sf" "$tackle_sf/task-board.md"; do if [ -L "$tackle_lq" ]; then printf 'linked board refused: %s\n' "$tackle_lq" >&2; exit 2; fi; done; done
if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; row2_rc=0; for f in "$ws/board.md" "$ws/log.md" "$ws/usage.md" "$ws/log-archive.md" "$ws/coordinator.md" "$ws/HANDOFF.md" "$ws/evidence" "$ws/points"; do if ! { [ ! -e "$f" ] && [ ! -L "$f" ]; }; then echo "mixed workspace paths: $f"; row2_rc=1; fi; done; for f in "$ws/plan.md" "$ws/history.md" "$ws/resource-usage.md"; do if [ ! -f "$f" ]; then echo "missing: $f"; row2_rc=1; fi; done; if [ ! -d "$ws/tasks" ]; then echo "missing tasks directory: $ws"; row2_rc=1; fi; prefix=T-; reg=" "; for f in docs/plans/*/tasks/*.md; do if [ -f "$f" ] && [ ! -L "$f" ]; then reg="$reg$f "; fi; done; set --; for f in "$ws"/tasks/*.md; do if [ -f "$f" ] && [ ! -L "$f" ]; then set -- "$@" "$f"; fi; done; if [ "$#" -eq 0 ]; then echo "missing task briefs: $ws"; row2_rc=1; fi; if [ ! -f "$ws/plan.md" ]; then exit 1; fi; if awk -v prefix="$prefix" -v ws="$ws" -v boardfile="$board" -v decl="$decl" -v regular="$reg" 'BEGIN{FS=sprintf("%c",124); nref=0; sib_n=split(decl,sib_w," "); for(sib_i=1;sib_i<=sib_n;sib_i++){split(sib_w[sib_i],sib_p,":"); if(sib_p[1]=="a" && !(sib_p[2] in sibling)) sibling[sib_p[2]]=sib_p[3]}} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function sibscan(s,owner,record,   m,ref,slug,key,out){ out=""; while(match(s,/T-[0-9]+ [[][a-z0-9][a-z0-9-]*[]]/)){ m=substr(s,RSTART,RLENGTH); ref=substr(m,1,index(m," ")-1); slug=substr(m,index(m,"[")+1); slug=substr(slug,1,length(slug)-1); if(record){ key=owner SUBSEP ref SUBSEP slug; if(!(key in sseen)){sseen[key]=1; sref[++nref]=key} } if(record + (slug in sibling)) out=out substr(s,1,RSTART-1) " "; else out=out substr(s,1,RSTART+RLENGTH-1); s=substr(s,RSTART+RLENGTH) } return out s} function sibbrief(b,   rest,sx,name,file,s){ rest=substr(b,4); sx=index(rest,"/"); if(sx<2) return ""; name=substr(rest,1,sx-1); if(substr(rest,sx+1,6)!="tasks/") return ""; file=substr(rest,sx+7); if(file=="") return ""; if(index(file,"/")>0) return ""; if(index(file,"..")>0) return ""; for(s in sibling) if(sibling[s]==name) return "docs/plans/" name "/tasks/" file; return ""} function trim(s){sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); return s} function refs(s,id){while(match(s,/[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*/)){id=substr(s,RSTART,RLENGTH); used[id]=1; s=substr(s,RSTART+RLENGTH)}} {cell_n=table_cells($0,cell)} FILENAME==ws "/plan.md" {if(($0 ~ /^ ? ? ?```/) + ($0 ~ /^ ? ? ?~~~/)){t=trim($0); if(!match(t,/^```+/)) match(t,/^~~~+/); marker=substr(t,RSTART,RLENGTH); tail=trim(substr(t,RLENGTH+1)); if(!fence) fence=marker; else if(substr(marker,1,1)==substr(fence,1,1) && length(marker)>=length(fence) && tail=="") fence=""; next} if(fence) next; if((($0 " ") ~ /^ ? ? ?##[[:space:]]+5[.] Point decomposition[[:space:]]/) + (($0 " ") ~ /^ ? ? ?##[[:space:]]+5[.] Task decomposition[[:space:]]/)){section=1; next} if(($0 " ") ~ /^ ? ? ?##?[[:space:]]/) section=0; if(section && cell_n>1 && cell[1] ~ /^[[:space:]]*$/){id=trim(cell[2]); sub(/^[*][*]/,"",id); sub(/[*][*]$/,"",id); if(match(id,/^[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*/)){id=substr(id,RSTART,RLENGTH); declared[id]=1; if(substr(id,1,2)!=prefix) print "mixed plan identity: " id}} next} FILENAME==boardfile {id=trim(cell[2]); if(id ~ /^[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*$/){used[id]=1; board[id]=1; if(substr(id,1,2)!=prefix) print "mixed board identity: " id; refs(sibscan(cell[5],id,1)); brief=trim(cell[4]); if(brief ~ /^`[^`]+`$/) brief=substr(brief,2,length(brief)-2); path=""; if(index(brief,"../")==1){path=sibbrief(brief); if(path=="") print "brief " brief " for task " id " is outside the workspace"} else {if(index(brief,"tasks/")!=1) print "mixed brief path: " brief; path=ws "/" brief} if(path!=""){result=0; first=""; if(index(regular," " path " ")) while((getline line < path)>0){result=1; if((line ~ /^[[:space:]]*$/) + (line ~ /^[[:space:]]*<a[[:space:]]+id=/)) continue; first=line; break} close(path); if(result<1) print "missing brief: " brief; else if((first " ") !~ ("^# Task " id "[[:space:]]")) print "mismatched brief heading: " brief} } next} (($0 " ") ~ /^[[:space:]]*#[[:space:]]*[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*[[:space:]]/) + (($0 " ") ~ /^[[:space:]]*#[[:space:]]*Task[[:space:]]+[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*[[:space:]]/) {ln=sibscan($0,"",0); if(match(ln,/[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*/)) used[substr(ln,RSTART,RLENGTH)]=1} /^[[:space:]]*(-[[:space:]]*)?([*][*])?Depends([ -])on([*][*])?:/ {refs(sibscan($0,"",0))} END{for(k=1;k<=nref;k++){split(sref[k],sp,SUBSEP); owner=sp[1]; rf=sp[2]; sl=sp[3]; if(!(sl in sibling)){print "task " owner " depends on " rf " [" sl "], but no sibling named " sl " is declared"; continue} if(!(sl in bstate)){bstate[sl]="refused"; bp="docs/plans/" sibling[sl] "/task-board.md"; while((getline bl < bp)>0){if(bl=="Schema: tackle-workspace/5") bstate[sl]="ok"; nb=table_cells(bl,bf); if(nb>=2) sboard[sl SUBSEP trim(bf[2])]=1} close(bp); if(bstate[sl]=="refused") print "sibling " sl " has no tackle-workspace/5 task-board.md at docs/plans/" sibling[sl]} if(bstate[sl]=="refused") continue; if(!((sl SUBSEP rf) in sboard)) print "task " owner " depends on " rf " [" sl "], which is not on the sibling" sprintf("%c",39) "s board"} for(id in used) if(!(id in declared)) print "unresolved: " id; for(id in declared) if(!(id in board)) print "missing board task: " id}' "$ws/plan.md" "$board" "$@"; then :; else exit $?; fi
set -- "$board" "$ws/plan.md"; for b in $(awk -v P="$ws/" 'function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} BEGIN{FS=sprintf("%c",124)} /^```/{f=!f; next} f{next} substr($0,1,1)==sprintf("%c",124) { row_n=table_cells($0,row_cells); if (bc==0) { for(i=2;i<row_n;i++){ c=row_cells[i]; gsub(/^[[:space:]]+/,"",c); gsub(/[[:space:]]+$/,"",c); if (c=="Brief") bc=i } next } c=row_cells[bc]; gsub(/[`[:space:]]/,"",c); if (c ~ /^tasks\/[^\/]+\.md$/) print P c }' "$board"); do if [ -f "$b" ] && [ ! -L "$b" ]; then set -- "$@" "$b"; fi; done
awk -v P="$ws/" -v decl="$decl" '
function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n}
function trim(s){ gsub(/^[[:space:]]+/,"",s); gsub(/[[:space:]]+$/,"",s); return s }
function closed(t){ return (st[t]=="Complete") + (st[t]=="Skipped") + (st[t]=="Unverifiable") }
function sibstatus(slug,id,   path,line,n,c,i,h,sc,tc,r){ if (!(slug in sibling)) return ""; path="docs/plans/" sibling[slug] "/task-board.md"; h=0; r=""
  while ((getline line < path) > 0) { if (substr(line,1,1)!=sprintf("%c",124)) continue; n=table_cells(line,c)
    if (!h) { for(i=2;i<n;i++){ if (trim(c[i])=="Status") sc=i; if (trim(c[i])=="Task") tc=i } if (sc && tc) h=1; continue }
    if (trim(c[tc])==id) r=trim(c[sc]) }
  close(path); return r }
BEGIN{ FS=sprintf("%c",124); sib_n=split(decl,sib_w," "); for(sib_i=1;sib_i<=sib_n;sib_i++){split(sib_w[sib_i],sib_p,":"); if(sib_p[1]=="b") sibling[sib_p[2]]=sib_p[3]} }
FNR==1 { fence=0 }
FILENAME ~ /task-board\.md$/ {
  if ($0 ~ /^```/) { fence=!fence; next } if (fence) next
  if (substr($0,1,1)!=sprintf("%c",124)) next
  row_n=table_cells($0,row_cells)
  if (!hdr) { for(i=2;i<row_n;i++){ c=trim(row_cells[i]); if(c=="Task") tc=i; if(c=="Brief") bc=i; if(c=="Depends on") dc=i; if(c=="Status") sc=i } if (tc && bc) hdr=1; next }
  t=trim(row_cells[tc]); gsub(/[*`]/,"",t); if (t !~ /^T-[0-9]+$/) next
  nt++; order[nt]=t; b=row_cells[bc]; gsub(/[`[:space:]]/,"",b); task[P b]=t; st[t]=trim(sc ? row_cells[sc] : $0); d=dc ? row_cells[dc] : $0; gsub(/`/,"",d); dep[t]=d; next }
FILENAME ~ /plan\.md$/ {
  if ($0 ~ /^```/) { fence=!fence; next } if (fence) next
  if (($0 ~ /^## 5\. Task decomposition/) + ($0 ~ /^## 5\. Point decomposition/)) { in5=1; next } if ($0 ~ /^##? /) { in5=0; next }
  if ((!in5) + (substr($0,1,1)!=sprintf("%c",124))) next
  row_n=table_cells($0,row_cells)
  if (!tracehdr) { for(i=2;i<row_n;i++){ c=trim(row_cells[i]); if(c=="Task") taskcol=i; if(c=="Traces to") tracecol=i } if (taskcol && tracecol) tracehdr=1; next }
  id=row_cells[taskcol]; if (!match(id,/T-[0-9]+/)) next; id=substr(id,RSTART,RLENGTH); r=row_cells[tracecol]
  while (match(r,/`[^`]+`/)) { k=substr(r,RSTART+1,RLENGTH-2); r=substr(r,RSTART+RLENGTH); if (!((k SUBSEP id) in seenk)) { seenk[k,id]=1; nk[k]++; tracer[k,nk[k]]=id; if (!(k in kseen)) { kseen[k]=1; nkeys++; keys[nkeys]=k } } }
  next }
{ t=task[FILENAME] }
/^```/ { fence=!fence; next } fence { next }
/^[[:space:]]*[-*+][[:space:]]+[*][*]Lineage[*][*]:/ { if (!closed(t)) { l=$0; while (match(l,/T-[0-9]+/)) { successor[substr(l,RSTART,RLENGTH)]=1; l=substr(l,RSTART+RLENGTH) } } }
END {
  for (i=1;i<=nt;i++) { t=order[i]; if (closed(t)) continue; d=dep[t]
    while (match(d,/T-[0-9]+( [[][a-z0-9][a-z0-9-]*[]])?/)) { ref=substr(d,RSTART,RLENGTH); d=substr(d,RSTART+RLENGTH)
      if (index(ref," [")) { id=substr(ref,1,index(ref," ")-1); slug=substr(ref,index(ref,"[")+1); slug=substr(slug,1,length(slug)-1); if (sibstatus(slug,id)=="Skipped") printf "dependency on skipped: %s on %s\n", t, ref }
      else if (st[ref]=="Skipped") printf "dependency on skipped: %s on %s\n", t, ref } }
  for (i=1;i<=nkeys;i++) { k=keys[i]; dead=1; for (j=1;j<=nk[k];j++) { o=tracer[k,j]; if (st[o]!="Skipped") dead=0; else if (o in successor) dead=0 }
    if (dead) printf "dead requirement owner: %s\n", k }
}' "$@"
rc=$?; if [ "$rc" -ne 0 ]; then exit "$rc"; fi
if [ -f "$ws/requirements-delta.md" ]; then
  awk '
  function uncomment(s,   p,q) {
    while (1) {
      if (comment) { q=index(s,"-->"); if (!q) return ""; s=substr(s,q+3); comment=0 }
      p=index(s,"<!--"); if (!p) return s
      q=index(substr(s,p+4),"-->")
      if (!q) { comment=1; return substr(s,1,p - 1) }
      s=substr(s,1,p - 1) substr(s,p+q+6)
    }
  }
  function fence_mark(s,   t,c,n) {
    t=s; sub(/^[[:space:]]*/,"",t); c=substr(t,1,1)
    if (c!="`" && c!="~") return 0
    n=0; while (substr(t,n+1,1)==c) n++
    if (n<3) return 0
    if (fence) {
      if (c==fence && n>=fence_len && substr(t,n+1) ~ /^[[:space:]]*$/) { fence=""; fence_len=0 }
    } else { fence=c; fence_len=n }
    return 1
  }
  {
    if (fence) { fence_mark($0); next }
    s=uncomment($0)
    if (fence_mark(s)) next
    if (s !~ /^[[:space:]]*###[[:space:]]+/) next
    sub(/^[[:space:]]*###[[:space:]]+/,"",s)
    if (match(s,/^REQ-[A-Za-z0-9][A-Za-z0-9-]*/)) {
      id=substr(s,1,RLENGTH); rest=substr(s,RLENGTH+1)
      if ((rest=="") + (rest ~ /^[[:space:]]/)) {
        seen[id]++
        if (seen[id]==2) printf "duplicate requirement definition: %s\n", id
      }
    }
  }' "$ws/requirements-delta.md"
fi
exit "$row2_rc"'''
ROW_03 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; awk 'BEGIN{FS=sprintf("%c",124)} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function tfield(i){if(i==0) return $0; return data_cells[(i in header_map) ? header_map[i] : i]} function tcell(i, c){c=tfield(i); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} FNR==1{for(map_key in header_map) delete header_map[map_key]} {data_count=table_cells($0,data_cells)} function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} pend>0 {for(map_key in header_map) delete header_map[map_key]; header_count=table_cells($0,header_cells); raw_count=split($0,raw_header,sprintf("%c",124)); for(raw_i=1;raw_i<=raw_count;raw_i++){raw_name=raw_header[raw_i]; sub(/^[[:space:]]+/,"",raw_name); sub(/[[:space:]]+$/,"",raw_name); for(decoded_i=1;decoded_i<=header_count;decoded_i++){decoded_name=header_cells[decoded_i]; sub(/^[[:space:]]+/,"",decoded_name); sub(/[[:space:]]+$/,"",decoded_name); if(raw_name==decoded_name){header_map[raw_i]=decoded_i; break}}}} data_cells[2] ~ /^[[:space:]]*[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*[[:space:]]*$/ && data_count>3 {status=tcell(col ? col : 6); ok=(status=="Draft") + (status=="Ready to run") + (status=="In progress") + (status=="Checking") + (status=="Complete") + (status=="Blocked") + (status=="Interrupted") + (status=="Skipped") + (status=="Unverifiable") + (status=="Waiting on owner"); if(!ok) print "bad status:" $0}' "$board"'''
ROW_04 = r'''LC_ALL=C; export LC_ALL; set -- docs/plans/<slug>/plan.md; r=docs/plans/<slug>/reference.md; if [ -L "$r" ]; then :; elif [ -e "$r" ] && [ ! -f "$r" ]; then :; else set -- "$@" "$r"; fi; for f in docs/plans/<slug>/tasks/*.md; do if [ -f "$f" ] && [ ! -L "$f" ]; then set -- "$@" "$f"; fi; done; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then set -- docs/plans/<slug>/plan.md; if [ -f "$r" ] && [ ! -L "$r" ]; then set -- "$@" "$r"; fi; fi; awk 'function check(c,p,n,q,s,ok,f,i,L){p=c; sub(/:.*/,"",p); if ((substr(p,1,1)=="/") + (p=="..") + (p ~ /^\.\.\//) + (p ~ /\/\.\.\//) + (p ~ /\/\.\.$/)) {print FILENAME ":" FNR " stale: " c; return} n=c; sub(/^[^:]*:/,"",n); n=n+0; split(c,q,"\""); s=q[2]; ok=0; f=p; i=0; while((getline L < f)>0){i++; if(i==n && index(L,s)) ok=1} close(f); if(i==0){f="docs/plans/<slug>/" p; while((getline L < f)>0){i++; if(i==n && index(L,s)) ok=1} close(f)} if(!ok) print FILENAME ":" FNR " stale: " c} {rest=$0; while(match(rest,/[A-Za-z0-9_\/.-]+\.[a-z]+:[0-9]+(-[0-9]+)? — "/)){head=substr(rest,RSTART,RLENGTH); rest=substr(rest,RSTART+RLENGTH); if(match(rest,/^[^"]+"/)){check(head substr(rest,1,RLENGTH)); rest=substr(rest,RLENGTH+1)} else {print FILENAME ":" FNR " malformed: " head rest; rest=""}}}' "$@"'''
ROW_05 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 1; fi; if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; set -- docs/plans/<slug>/plan.md; for f in docs/plans/<slug>/tasks/*.md; do if [ -f "$f" ]; then set -- "$@" "$f"; fi; done; if awk '/^```/{f=!f;next} !f && /^[[:space:]]*(-[[:space:]]*)?([*][*])?Status([*][*])?:/ {print FILENAME ":" FNR ": duplicated Status declaration";bad=1} END{exit !bad}' "$@"; then exit 0; else code=$?; if [ "$code" -ne 1 ]; then exit "$code"; fi; fi; grep -n -e 🔴 -e 🟡 -e ⏸ -e 🟢 -e ⚪ "$@"'''
ROW_06 = r'''LC_ALL=C; export LC_ALL; ws=docs/plans/<slug>; history="$ws/history.md"; archive="$ws/history-archive.md"; set -e; if [ ! -f "$history" ]; then echo "row6: missing ${history##*/}"; exit 1; fi; for f in "$archive" "$history"; do if [ -f "$f" ]; then awk 'BEGIN{prev=""} /^## 20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/{d=substr($2,1,10); if(prev != "" && d < prev) {print "row6: out of order: " FILENAME ": " $0; bad=1} prev=d} END{if(bad) exit 1}' "$f"; fi; done; if [ -f "$archive" ]; then awk 'FNR==1{file++} file==1 && /^## 20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/{archive_last=substr($2,1,10)} file==2 && /^## 20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/ && history_first==""{history_first=substr($2,1,10)} END{if(archive_last!="" && history_first!="" && archive_last>history_first){print "row6: archive newer than log oldest: " archive_last " > " history_first; exit 1}}' "$archive" "$history"; fi'''
ROW_07 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; board=docs/plans/<slug>/task-board.md; closed=' '; if [ -f "$board" ]; then closed=" $(awk 'BEGIN{FS=sprintf("%c",124)} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function tfield(i){if(i==0) return $0; return data_cells[(i in header_map) ? header_map[i] : i]} function tcell(i, c){c=tfield(i); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} FNR==1{for(map_key in header_map) delete header_map[map_key]} {data_count=table_cells($0,data_cells)} function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} pend>0 {for(map_key in header_map) delete header_map[map_key]; header_count=table_cells($0,header_cells); raw_count=split($0,raw_header,sprintf("%c",124)); for(raw_i=1;raw_i<=raw_count;raw_i++){raw_name=raw_header[raw_i]; sub(/^[[:space:]]+/,"",raw_name); sub(/[[:space:]]+$/,"",raw_name); for(decoded_i=1;decoded_i<=header_count;decoded_i++){decoded_name=header_cells[decoded_i]; sub(/^[[:space:]]+/,"",decoded_name); sub(/[[:space:]]+$/,"",decoded_name); if(raw_name==decoded_name){header_map[raw_i]=decoded_i; break}}}} FNR==1{bcol=0; bpend=0} bpend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {bcol=bpend-1} {bpend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){bpend=colof("Brief")+1} data_cells[2] ~ /[PT]-[A-Za-z0-9]/ && data_count>3 {status=tcell(col ? col : 6); k=(status=="Complete")+(status=="Skipped")+(status=="Unverifiable"); b=tcell(bcol ? bcol : 4); gsub(/[`[:space:]]/,"",b); if(b ~ /^tasks\// && b !~ /[.][.]/){if(k) cl[b]=1; else op[b]=1}} END{for(b in cl) if(!(b in op)) printf "docs/plans/<slug>/%s ", b}' "$board") "; fi; set -- docs/plans/<slug>/design-contract.md docs/plans/<slug>/tasks/*.md; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then set -- "$@" docs/plans/<slug>/plan.md; fi; for f do if [ -f "$f" ]; then :; else continue; fi; case "$closed" in *" $f "*) continue;; esac; for id in $(awk '{while(match($0,/SEALED: D-[0-9]+/)){print substr($0,RSTART+8,RLENGTH-8); $0=substr($0,RSTART+RLENGTH)}}' "$f"); do if [ -f docs/plans/<slug>/decisions.md ]; then state=$(awk -v id="$id" '{sub(/\r$/,"")} substr($0,1,2)=="##" && $1=="##" && $2==id {found=1; if(index($0,"⤴") + index(tolower($0),"· superseded by d-")) superseded=1} END{if(superseded) print "superseded"; else if(found) print "active"; else print "missing"}' docs/plans/<slug>/decisions.md); else state=missing; fi; if [ "$state" = missing ]; then echo "missing seal: $id"; elif [ "$state" = superseded ]; then echo "superseded seal: $id"; fi; done; done'''
ROW_08 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/*/task-board.md; do for tackle_lq in "${tackle_lk%/task-board.md}" "$tackle_lk"; do if [ -L "$tackle_lq" ]; then printf 'linked board refused: %s\n' "$tackle_lq" >&2; exit 2; fi; done; done; set --; for f in docs/plans/*/task-board.md docs/plans/*/tasks/*.md; do if ! { [ ! -e "$f" ] && [ ! -L "$f" ]; }; then set -- "$@" "$f"; fi; done; l=; trap 'if [ -n "$l" ]; then rm -f "$l"; fi' EXIT; for tackle_sg in HUP INT TERM; do trap 'if [ -n "$l" ]; then rm -f "$l"; l=; fi; trap - '"$tackle_sg"'; kill -s '"$tackle_sg"' $$' "$tackle_sg"; done; if [ "$#" -gt 0 ] && l=$(mktemp "${TMPDIR:-/tmp}/tackle-row08.XXXXXX"); then find . \( -path '*/eval/scenarios/*/variants/h*' -o -name heldout \) -prune -o -type l -print > "$l" 2>/dev/null; awk -v links="$l" 'BEGIN{FS=sprintf("%c",124); while((getline line < links) > 0) link[line]=1; close(links)} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function tfield(i){if(i==0) return $0; return data_cells[(i in header_map) ? header_map[i] : i]} function tcell(i, c){c=tfield(i); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} FNR==1{for(map_key in header_map) delete header_map[map_key]} {data_count=table_cells($0,data_cells)} function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} pend>0 {for(map_key in header_map) delete header_map[map_key]; header_count=table_cells($0,header_cells); raw_count=split($0,raw_header,sprintf("%c",124)); for(raw_i=1;raw_i<=raw_count;raw_i++){raw_name=raw_header[raw_i]; sub(/^[[:space:]]+/,"",raw_name); sub(/[[:space:]]+$/,"",raw_name); for(decoded_i=1;decoded_i<=header_count;decoded_i++){decoded_name=header_cells[decoded_i]; sub(/^[[:space:]]+/,"",decoded_name); sub(/[[:space:]]+$/,"",decoded_name); if(raw_name==decoded_name){header_map[raw_i]=decoded_i; break}}}} function trim(s){sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); return s} function finish(){if(cont){flush()}else if(touches && !count) print "unresolved scope: " location " (empty Write scope)"; touches=0; count=0} function flush(){if(wrapped) sub(/[[:space:]]*[.,][[:space:]]*$/,"",buf); if(buf!="") parse(buf); touches=0; count=0; buf=""; cont=0; wrapped=0} function scope(raw,a,n,i,path,k,prefix){raw=trim(raw); count++; if((raw !~ /^[[:alnum:]_.\/-]+$/) + (raw ~ /^\//) + (("/" raw "/") ~ /\/[.][.]\//)){print "unresolved scope: " raw; return} n=split(raw,a,"/"); for(i=1;i<=n;i++){if((a[i]=="") + (a[i]==".")) continue; if(path!="") path=path "/"; path=path a[i]; prefix="./" path; if(prefix in link){print "unresolved scope: " raw " (symlink component)"; return}} if(path==""){print "unresolved scope: " raw; return} for(k in paths) if(owners[k]!=ws && ((path==paths[k]) + (index(path,paths[k] "/")==1) + (index(paths[k],path "/")==1))) print "collision: " raw " (" owners[k] " + " ws ")"; k=ws SUBSEP path; paths[k]=path; owners[k]=ws} function annotations(s,i,c,quoted,depth,out){for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c=="`" && !depth){quoted=!quoted; out=out c} else if(!quoted && c=="(" && (depth + (i==1) + (substr(s,i-1,1) ~ /[[:space:]]/))) depth++; else if(depth){if(c==")") depth--} else out=out c} if(depth){print "unresolved scope: " s; return ""} return out} function parse(s,a,n,i,part,quoted){s=annotations(s); n=split(s,a,","); for(i=1;i<=n;i++){part=trim(a[i]); quoted=0; while(match(part,/^`[^`]+`/)){quoted=1; scope(substr(part,RSTART+1,RLENGTH-2)); part=trim(substr(part,RSTART+RLENGTH))} if(!quoted){sub(/[[:space:]]+[(].*$/,"",part); scope(part)} else if(part!="" && part !~ /^[(].*[)]$/) print "unresolved scope: " part}} FNR==1 {finish(); split(FILENAME,w,"/"); ws=w[3]} FILENAME ~ /\/task-board[.]md$/ {id=tcell(2); status=tcell(col ? col : 6); if(id ~ /^[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*$/ && ((status=="In progress") + (status=="Checking") + (status=="Interrupted") + (status=="Waiting on owner"))) active[ws]=1; next} !active[ws] {next} (($0 " ") ~ /^[[:space:]]*([-*+][[:space:]]*)?([*][*])?Write scope([*][*])?[[:space:]:]/) {finish(); touches=1; location=FILENAME ":" FNR; s=$0; sub(/^[[:space:]]*([-*+][[:space:]]*)?([*][*])?Write scope([*][*])?/,"",s); s=trim(s); sub(/^[(][^)]*[)][[:space:]]*:/,":",s); if(substr(s,1,1)==":"){s=trim(substr(s,2)); if(s!=""){buf=s; cont=1; wrapped=0}} next} touches && cont && /^[[:space:]]*$/ {flush(); next} touches && cont && /^[[:space:]]*[-*+][[:space:]]+[*][*]/ {flush(); next} touches && cont {buf=buf " " trim($0); wrapped=1; next} touches && /^[[:space:]]*$/ {next} touches && /^[[:space:]]*[-*+][[:space:]]+/ && $0 !~ /^[[:space:]]*[-*+][[:space:]]+[*][*]/ {s=$0; sub(/^[[:space:]]*[-*+][[:space:]]+/,"",s); parse(s); next} touches {finish()} END{finish()}' "$@"; rm -f "$l" && l=; fi'''
ROW_09 = r'''LC_ALL=C; export LC_ALL; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; set --; for f in docs/plans/<slug>/tasks/*.md; do if [ -f "$f" ]; then set -- "$@" "$f"; fi; done; if [ "$#" -gt 0 ]; then awk 'function report(){if(type=="discovery" && !rounds) print "discovery task without Rounds budget: " file; if(type=="experiment" && !(metric && threshold && rounds)) print "experiment task missing metric fields: " file} function crun(s,c, n){n=0; while(substr(s,n+1,1)==c) n++; return n} function corridor(c, n,i,kv,eq,k,v,miss,parts,seen,keys,met){n=split(c,parts,/;/); for(i=1;i<=n;i++){kv=parts[i]; eq=index(kv,"="); if(!eq) continue; k=substr(kv,1,eq-1); v=substr(kv,eq+1); sub(/^[[:space:]]+/,"",k); sub(/[[:space:]]+$/,"",k); sub(/^[[:space:]]+/,"",v); sub(/[[:space:]]+$/,"",v); if(k in met) print "corridor part repeated: " k ": " FILENAME; met[k]=1; if(v!="") seen[k]=v} split("files invariants budget review verification",keys," "); miss=""; for(i=1;i<=5;i++) if(!(keys[i] in seen)) miss=miss " " keys[i]; if(miss!="") print "corridor missing" miss ": " FILENAME; else if(seen["budget"] !~ /^[1-9][0-9]*$/) print "corridor budget is not a positive number of full cycles: " FILENAME} FNR==1{if(file!="") report(); file=FILENAME; type=""; rounds=0; metric=0; threshold=0; fence=0; cf=""} {inc=0; u=$0; sub(/^ /,"",u); sub(/^ /,"",u); sub(/^ /,"",u); ch=substr(u,1,1); if(cf!=""){inc=1; k=crun(u,cf); if(k>=cfl && substr(u,k+1) ~ /^[[:space:]]*$/) cf=""} else if(((ch=="`")+(ch=="~")) && crun(u,ch)>=3){inc=1; cf=ch; cfl=crun(u,ch)}} !inc && /^ ? ? ?([-*+][[:space:]]+)?[*][*]Corridor[*][*]:/{c=$0; sub(/^ /,"",c); sub(/^ /,"",c); sub(/^ /,"",c); sub(/^([-*+][[:space:]]+)?[*][*]Corridor[*][*]:[[:space:]]*/,"",c); if(index(c,"(repair tasks only")!=1) corridor(c)} /^```/{fence=!fence; next} fence{next} /^[[:space:]]*([-*+][[:space:]]+)?[*][*]Type[*][*]:[[:space:]]*`?discovery/{type="discovery"} /^[[:space:]]*([-*+][[:space:]]+)?[*][*]Type[*][*]:[[:space:]]*`?experiment/{type="experiment"} (($0 ~ /[*][*]Rounds[*][*]:[[:space:]]*[^[:space:]]/) + ($0 ~ /[*][*]Rounds:[*][*][[:space:]]*[^[:space:]]/) + ($0 ~ /^[[:space:]]*([-*+][[:space:]]+)?Rounds:[[:space:]]*[^[:space:]]/)){rounds=1} (($0 ~ /[*][*]Metric[*][*]:[[:space:]]*[^[:space:]]/) + ($0 ~ /[*][*]Metric:[*][*][[:space:]]*[^[:space:]]/) + ($0 ~ /^[[:space:]]*([-*+][[:space:]]+)?Metric:[[:space:]]*[^[:space:]]/)){metric=1} (($0 ~ /[*][*]Threshold[*][*]:[[:space:]]*[^[:space:]]/) + ($0 ~ /[*][*]Threshold:[*][*][[:space:]]*[^[:space:]]/) + ($0 ~ /^[[:space:]]*([-*+][[:space:]]+)?Threshold:[[:space:]]*[^[:space:]]/)){threshold=1} END{if(file!="") report()}' "$@"; fi'''
ROW_10 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; awk 'BEGIN{FS=sprintf("%c",124)} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function tfield(i){if(i==0) return $0; return data_cells[(i in header_map) ? header_map[i] : i]} function tcell(i, c){c=tfield(i); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} FNR==1{for(map_key in header_map) delete header_map[map_key]} {data_count=table_cells($0,data_cells)} function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} pend>0 {for(map_key in header_map) delete header_map[map_key]; header_count=table_cells($0,header_cells); raw_count=split($0,raw_header,sprintf("%c",124)); for(raw_i=1;raw_i<=raw_count;raw_i++){raw_name=raw_header[raw_i]; sub(/^[[:space:]]+/,"",raw_name); sub(/[[:space:]]+$/,"",raw_name); for(decoded_i=1;decoded_i<=header_count;decoded_i++){decoded_name=header_cells[decoded_i]; sub(/^[[:space:]]+/,"",decoded_name); sub(/[[:space:]]+$/,"",decoded_name); if(raw_name==decoded_name){header_map[raw_i]=decoded_i; break}}}} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Verification"){vcol=colof("Verification")} data_cells[2] ~ /[PT]-[A-Za-z0-9]/ && data_count>3 {status=tcell(col ? col : 6); id=tcell(2); ref=tcell(vcol ? vcol : 7); if((status=="Complete") + (status=="Blocked") + (status=="Unverifiable")) if(ref!="reports/" id "-report.md") print "terminal task without verification reference: " $0; if(status=="Ready to run" && !(index(ref,"ready: ")==1 && length(ref)>7)) print "ready-to-run task missing ready citation: " $0}' "$board"
rc=$?; if [ "$rc" -ne 0 ]; then exit "$rc"; fi
set -- "$board"; if [ -f "$ws/questions.md" ]; then set -- "$@" "$ws/questions.md"; fi
awk '
function table_cells(s,a,   k,n,i,c,p) {
  for (k in a) delete a[k]
  p=sprintf("%c",124); n=1; a[n]=""
  for (i=1;i<=length(s);i++) {
    c=substr(s,i,1)
    if (c==p) {
      if (i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p
      else a[++n]=""
    } else a[n]=a[n] c
  }
  return n
}
function trim(s) { sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); return s }
function uncomment(s,   p,q) {
  while (1) {
    if (comment) { q=index(s,"-->"); if (!q) return ""; s=substr(s,q+3); comment=0 }
    p=index(s,"<!--"); if (!p) return s
    q=index(substr(s,p+4),"-->")
    if (!q) { comment=1; return substr(s,1,p - 1) }
    s=substr(s,1,p - 1) substr(s,p+q+6)
  }
}
function fence_mark(s,   t,c,n) {
  t=s; sub(/^[[:space:]]*/,"",t); c=substr(t,1,1)
  if (c!="`" && c!="~") return 0
  n=0; while (substr(t,n+1,1)==c) n++
  if (n<3) return 0
  if (fence) {
    if (c==fence && n>=fence_len && substr(t,n+1) ~ /^[[:space:]]*$/) { fence=""; fence_len=0 }
  } else { fence=c; fence_len=n }
  return 1
}
FNR==1 { fence=""; fence_len=0; comment=0 }
{
  if (fence) { fence_mark($0); next }
  s=uncomment($0)
  if (fence_mark(s)) next
}
FILENAME==ARGV[1] {
  if (substr(s,1,1)!=sprintf("%c",124)) next
  count=table_cells(s,cells)
  if (!header) {
    for (i=2;i<count;i++) {
      c=trim(cells[i])
      if (c=="Status") sc=i
      if (c=="Verification") vc=i
    }
    if (sc && vc) header=1
    next
  }
  status=trim(cells[sc]); ref=trim(cells[vc])
  if (status!="Waiting on owner") next
  if (match(ref,/^waiting:[[:space:]]*Q-[0-9]+/)) {
    prefix=substr(ref,1,RLENGTH); rest=substr(ref,RLENGTH+1)
    if ((rest=="") + (rest ~ /^[[:space:]]/)) {
      sub(/^waiting:[[:space:]]*/,"",prefix)
      wanted[prefix]=1
    }
  }
  next
}
{
  if (s !~ /^[[:space:]]*##[[:space:]]+/) next
  sub(/^[[:space:]]*##[[:space:]]+/,"",s)
  if (match(s,/^Q-[0-9]+/)) {
    id=substr(s,1,RLENGTH); rest=substr(s,RLENGTH+1)
    if ((rest=="") + (rest ~ /^[[:space:]]/)) found[id]=1
  }
}
END { for (id in wanted) if (!(id in found)) printf "waiting question missing: %s\n", id }
' "$@"'''
ROW_11 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; usage="$ws/resource-usage.md"; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; set -e; sep=$(printf '\174'); if [ -f "$usage" ]; then ids=$(awk 'BEGIN{FS=sprintf("%c",124)} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function tfield(i){if(i==0) return $0; return data_cells[(i in header_map) ? header_map[i] : i]} function tcell(i, c){c=tfield(i); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} FNR==1{for(map_key in header_map) delete header_map[map_key]} {data_count=table_cells($0,data_cells)} function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} pend>0 {for(map_key in header_map) delete header_map[map_key]; header_count=table_cells($0,header_cells); raw_count=split($0,raw_header,sprintf("%c",124)); for(raw_i=1;raw_i<=raw_count;raw_i++){raw_name=raw_header[raw_i]; sub(/^[[:space:]]+/,"",raw_name); sub(/[[:space:]]+$/,"",raw_name); for(decoded_i=1;decoded_i<=header_count;decoded_i++){decoded_name=header_cells[decoded_i]; sub(/^[[:space:]]+/,"",decoded_name); sub(/[[:space:]]+$/,"",decoded_name); if(raw_name==decoded_name){header_map[raw_i]=decoded_i; break}}}} data_cells[2] ~ /[PT]-[A-Za-z0-9]/ && data_count>3 {status=tcell(col ? col : 6); if(status=="Complete") print tcell(2)}' "$board"); for id in $ids; do if ! grep -Fq "${sep} $id " "$usage"; then echo "row11: done task without usage row: $id"; exit 1; fi; done; fi'''
ROW_12 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; reg=" "; for f in docs/plans/*/tasks/*.md; do if [ -f "$f" ] && [ ! -L "$f" ]; then reg="$reg$f "; fi; done; set --; for f in docs/plans/<slug>/tasks/*.md; do if [ -f "$f" ] && [ ! -L "$f" ]; then set -- "$@" "$f"; fi; done; if [ "$#" -eq 0 ]; then echo "missing task briefs"; exit 1; fi; awk -v ws="$ws" -v boardfile="$board" -v regular="$reg" 'BEGIN{FS=sprintf("%c",124); fence3=sprintf("%c%c%c",96,96,96); bt=sprintf("%c",96)} function report(){if(tier && !reason) print file ": Tier without Tier reason"; if(esc && !tier) print file ": Escalation without Tier"; if(effdev && !tier && !reason) print file ": Effort without Tier reason"} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function tfield(i){if(i==0) return $0; return data_cells[(i in header_map) ? header_map[i] : i]} function tcell(i, c){c=tfield(i); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} FNR==1{for(map_key in header_map) delete header_map[map_key]} {data_count=table_cells($0,data_cells)} function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} pend>0 {for(map_key in header_map) delete header_map[map_key]; header_count=table_cells($0,header_cells); raw_count=split($0,raw_header,sprintf("%c",124)); for(raw_i=1;raw_i<=raw_count;raw_i++){raw_name=raw_header[raw_i]; sub(/^[[:space:]]+/,"",raw_name); sub(/[[:space:]]+$/,"",raw_name); for(decoded_i=1;decoded_i<=header_count;decoded_i++){decoded_name=header_cells[decoded_i]; sub(/^[[:space:]]+/,"",decoded_name); sub(/[[:space:]]+$/,"",decoded_name); if(raw_name==decoded_name){header_map[raw_i]=decoded_i; break}}}} FILENAME==boardfile && data_cells[2] ~ /[PT]-[A-Za-z0-9]/ && data_count>3 {status=tcell(col ? col : 6); tid=tcell(2); brief=data_cells[4]; sub(/^[[:space:]]+/,"",brief); sub(/[[:space:]]+$/,"",brief); if(substr(brief,1,1)==bt && substr(brief,length(brief),1)==bt) brief=substr(brief,2,length(brief)-2); bpath=ws "/" brief; bfirst=""; if(brief ~ /[.]md$/ && index(regular," " bpath " ")){while((getline bline < bpath)>0){if((bline ~ /^[[:space:]]*$/) + (bline ~ /^[[:space:]]*<a[[:space:]]+id=/)) continue; bfirst=bline; break} close(bpath)} own=((bfirst " ") ~ ("^# Task " tid "[[:space:]]")); if(own && ((status=="Complete") + (status=="Skipped") + (status=="Unverifiable"))) closed[bpath]=1; else opened[bpath]=1} FILENAME==boardfile {next} FNR==1{if(active) report(); file=FILENAME; active=(!(FILENAME in closed)) + (FILENAME in opened); tier=0; reason=0; esc=0; fenced=0; effdev=0} !active {next} {t=$0; sub(/^[[:space:]]*/,"",t)} (substr(t,1,3)==fence3) + (substr(t,1,3)=="~~~"){fenced=!fenced; next} /^[[:space:]]*([-*+][[:space:]]+)?\*\*Effort\*\*:/ {value=$0; sub(/^[[:space:]]*([-*+][[:space:]]+)?\*\*Effort\*\*:[[:space:]]*/, "", value); sub(/[[:space:]]+$/, "", value); if(value!="low" && value!="medium" && value!="high" && value!="max") print FILENAME ":" FNR ": " $0; if(!fenced && value!="low") effdev=1} !fenced && /^[[:space:]]*([-*+][[:space:]]+)?\*\*Tier\*\*:/ {tier=1; value=$0; sub(/^[[:space:]]*([-*+][[:space:]]+)?\*\*Tier\*\*:[[:space:]]*/, "", value); sub(/[[:space:]]+$/, "", value); if(value!="fast" && value!="standard" && value!="frontier") print FILENAME ":" FNR ": " $0} !fenced && /^[[:space:]]*([-*+][[:space:]]+)?\*\*Tier reason\*\*:/ {reason=1} !fenced && /^[[:space:]]*([-*+][[:space:]]+)?\*\*Escalation\*\*:/ {esc=1; value=$0; sub(/^[[:space:]]*([-*+][[:space:]]+)?\*\*Escalation\*\*:[[:space:]]*/, "", value); sub(/[[:space:]]+$/, "", value); if(value!="declared") print FILENAME ":" FNR ": " $0} END{if(active) report()}' "$board" "$@"'''
ROW_13 = r'''LC_ALL=C; export LC_ALL; ws=docs/plans/<slug>; history="$ws/history.md"; if [ -f "$history" ]; then :; else echo "row13: missing ${history##*/}"; exit 1; fi; t=; b=; if ! { [ ! -e docs/plans/<slug>/AGENTS.md ] && [ ! -L docs/plans/<slug>/AGENTS.md ]; }; then t=$(awk '/^Log archive threshold: [0-9]+/{print $NF; exit}' docs/plans/<slug>/AGENTS.md); b=$(awk '/^History entry budget: [0-9]+/{print $4; exit}' docs/plans/<slug>/AGENTS.md); fi; t=${t:-400}; b=${b:-120}; if [ "$(wc -l < "$history")" -le "$t" ]; then :; else echo "$history over archive threshold ($t)"; fi; awk -v f="$history" -v b="$b" 'BEGIN{m=b+0} function flush(n){n=last-start+1; if(open && n>m) print f ":" start ": entry over budget (" n " > " m ")"} /^## /{flush(); open=($0 ~ /^## 20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/); start=NR; last=NR; next} open && $0 !~ /^[[:space:]]*$/ {last=NR} END{flush()}' "$history"; awk 'function run(s,c, n){n=0; while(substr(s,n+1,1)==c) n++; return n} function add(kd){k++; kind[k]=kd; ln[k]=NR; txt[k]=t} { t=$0; u=t; sub(/^ /,"",u); sub(/^ /,"",u); sub(/^ /,"",u); if(fc!=""){ n=run(u,fc); if(n>=fl && substr(u,n+1) ~ /^[[:space:]]*$/) fc=""; next } if(inc){ if(index(t,"-->")) inc=0; next } c=substr(u,1,1); if(((c=="`")+(c=="~")) && run(u,c)>=3){ fc=c; fl=run(u,c); next } p=index(t,"<!--"); if(p){ inc=(index(substr(t,p+4),"-->")?0:1); next } if(t ~ /^### State snapshot/) last=NR; else if(t ~ /^## [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]/) add("S"); else if(t ~ /^- [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]/) add("S"); else if(substr(t,1,3)=="## ") add("U") } END { for(i=1;i<=k;i++){ if(kind[i]=="U") print "undated heading: " txt[i]; else if(last && ln[i]>last) print "snapshot drift: " txt[i] } }' "$history"'''
ROW_14 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; if sha256sum </dev/null >/dev/null 2>&1; then hs=sha256sum; elif shasum -a 256 </dev/null >/dev/null 2>&1; then hs='shasum -a 256'; else echo "row14: no sha256 tool"; exit 1; fi; act=" "; if [ -f "$ws/decisions.md" ]; then act=" $(awk 'function run(s,c, n){n=0; while(substr(s,n+1,1)==c) n++; return n} { u=$0; sub(/^ /,"",u); sub(/^ /,"",u); sub(/^ /,"",u); if(fc!=""){ n=run(u,fc); if(n>=fl && substr(u,n+1) ~ /^[[:space:]]*$/) fc=""; next } c=substr(u,1,1); if(((c=="`")+(c=="~")) && run(u,c)>=3){ fc=c; fl=run(u,c); next } if((($0 ~ /^## D-[0-9]+[ \t]/)+($0 ~ /^## D-[0-9]+$/)) && !index($0,"⤴") && !index(tolower($0),"superseded by")) { n=split($0,seg,"·"); for(i=2;i<=n;i++){ s=seg[i]; sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); if((s=="active")+(s=="✅ active")){ printf "%s ", $2; break } } } }' "$ws/decisions.md") "; fi; gate=0; if [ -f "$ws/AGENTS.md" ] && [ ! -L "$ws/AGENTS.md" ]; then gate=$(awk 'match($0,/\*\*Methodology: Tackle [0-9]+\.[0-9]+\.[0-9]+\*\*/){ s=substr($0,RSTART,RLENGTH); sub(/^\*\*Methodology: Tackle /,"",s); split(s,v,"."); g=(v[1]+0>10)+(v[1]+0==10)*(v[2]+0>=2); print g; exit }' "$ws/AGENTS.md"); fi; gate=${gate:-0}; set --; if [ -f "$ws/history-archive.md" ]; then set -- "$@" "$ws/history-archive.md"; fi; if [ -f "$ws/history.md" ]; then set -- "$@" "$ws/history.md"; fi; us=$(printf '\037'); recs=$(awk 'BEGIN{FS=sprintf("%c",124)} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function tfield(i){if(i==0) return $0; return data_cells[(i in header_map) ? header_map[i] : i]} function tcell(i, c){c=tfield(i); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function dcell(i, c){c=(i==0 ? $0 : data_cells[i]); sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} FNR==1{for(map_key in header_map) delete header_map[map_key]} {data_count=table_cells($0,data_cells)} function cell(i,c){c=$i; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=NF;i++) if(cell(i)==name) return i; return 0} FNR==1{col=0; pend=0} pend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} {pend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} pend>0 {for(map_key in header_map) delete header_map[map_key]; header_count=table_cells($0,header_cells); raw_count=split($0,raw_header,sprintf("%c",124)); for(raw_i=1;raw_i<=raw_count;raw_i++){raw_name=raw_header[raw_i]; sub(/^[[:space:]]+/,"",raw_name); sub(/[[:space:]]+$/,"",raw_name); for(decoded_i=1;decoded_i<=header_count;decoded_i++){decoded_name=header_cells[decoded_i]; sub(/^[[:space:]]+/,"",decoded_name); sub(/[[:space:]]+$/,"",decoded_name); if(raw_name==decoded_name){header_map[raw_i]=decoded_i; break}}}} FNR==1{bcol=0; bpend=0} bpend && $2 ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {bcol=bpend-1} {bpend=0} $2 !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){bpend=colof("Brief")+1} data_cells[2] ~ /[PT]-[A-Za-z0-9]/ && data_count>3 {status=(col ? tcell(col) : dcell(6)); k=(status=="Complete")+(status=="Skipped")+(status=="Unverifiable"); if(k){b=(bcol ? tcell(bcol) : dcell(4)); gsub(/[`[:space:]]/,"",b); id=dcell(2); valid=(id ~ /^[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*$/); print valid sprintf("%c",31) status sprintf("%c",31) b sprintf("%c",31) id}}' "$board"); nl=$(printf '\nx'); nl=${nl%x}; oifs=$IFS; set -f; IFS=$nl; for rec in $recs; do IFS=$oifs; ok=${rec%%"$us"*}; rest=${rec#*"$us"}; st=${rest%%"$us"*}; rest=${rest#*"$us"}; br=${rest%%"$us"*}; id=${rest#*"$us"}; r="$ws/reports/$id-report.md"; if [ "$ok" = 1 ] && [ -f "$r" ]; then :; elif [ "$st" = Complete ]; then echo "done task without closure report: $id"; continue; else continue; fi; has=; bad=; ex=; sb=; errs=; for t in $(awk 'function run(s,c, n){n=0; while(substr(s,n+1,1)==c) n++; return n} function valid(h){return (length(h)==64) && (h ~ /^[0-9a-f]+$/)} { u=$0; sub(/^ /,"",u); sub(/^ /,"",u); sub(/^ /,"",u); if(fc!=""){ n=run(u,fc); if(n>=fl && substr(u,n+1) ~ /^[[:space:]]*$/) fc=""; next } c=substr(u,1,1); if(((c=="`")+(c=="~")) && run(u,c)>=3){ fc=c; fl=run(u,c); next } p="**Brief sha256**:"; q="**Brief erratum**:"; if(index($0,p)==1){ n=split(substr($0,length(p)+1),f," "); has=1; if(n!=1) bad=1; else if(!valid(f[1])) bad=1; else sh=f[1]; next } if(index($0,q)==1){ n=split(substr($0,length(q)+1),f," "); if(n!=4) bad=1; else if(f[1] !~ /^D-[0-9]+$/) bad=1; else if(f[2]!="·") bad=1; else if(f[3]!="sha256") bad=1; else if(!valid(f[4])) bad=1; else { eh=f[4]; e[++k]=f[1] } } } END { if(has) printf "has "; if(bad) printf "bad "; ex=sh; if(eh!="") ex=eh; if(ex!="") printf "ex=%s ", ex; if(sh!="") printf "sb=%s ", sh; for(i=1;i<=k;i++) printf "err=%s ", e[i]; printf "\n" }' "$r"); do case $t in has) has=1;; bad) bad=1;; ex=*) ex=${t#ex=};; sb=*) sb=${t#sb=};; err=*) errs="$errs ${t#err=}";; esac; done; if [ -n "$bad" ]; then echo "malformed brief hash: $id"; continue; fi; hv=; if [ "$#" -gt 0 ]; then hv=$(awk -v id="$id" 'function run(s,c, n){n=0; while(substr(s,n+1,1)==c) n++; return n} FNR==1{fc=""} { u=$0; sub(/^ /,"",u); sub(/^ /,"",u); sub(/^ /,"",u); if(fc!=""){ n=run(u,fc); if(n>=fl && substr(u,n+1) ~ /^[[:space:]]*$/) fc=""; next } c=substr(u,1,1); if(((c=="`")+(c=="~")) && run(u,c)>=3){ fc=c; fl=run(u,c); next } if(done) next; l=$0; sub(/^[-*] /,"",l); p="Brief sha256 " id ":"; if(index(l,p)==1){ done=1; n=split(substr(l,length(p)+1),f," "); if(n==1 && length(f[1])==64 && f[1] ~ /^[0-9a-f]+$/) val=f[1]; else val="bad" } } END{if(done) print val}' "$@"); fi; if [ "$hv" = bad ]; then echo "malformed brief hash: $id"; continue; fi;  if [ -z "$ex" ] && [ -n "$hv" ]; then ex=$hv; fi; if [ -n "$ex" ]; then cur=none; case $br in *..*) ;; tasks/*) if [ -f "$ws/$br" ] && [ ! -L "$ws/$br" ]; then cur=$($hs < "$ws/$br"); cur=${cur%% *}; fi;; esac; if [ "$cur" = "$ex" ]; then :; else echo "closed brief changed: $id"; fi; fi; if [ -n "$hv" ] && [ "$hv" != "$sb" ]; then echo "rewritten brief hash: $id"; fi; for d in $errs; do case "$act" in *" $d "*) ;; *) echo "erratum without decision: $id $d";; esac; done; if [ -z "$has" ] && [ -z "$hv" ] && [ "$st" = Complete ] && [ "$gate" = 1 ]; then echo "missing brief hash: $id"; fi; done; IFS=$oifs; set +f'''
ROW_15 = r'''LC_ALL=C; export LC_ALL; w=; if ! { [ ! -e docs/plans/<slug>/AGENTS.md ] && [ ! -L docs/plans/<slug>/AGENTS.md ]; }; then w=$(awk '/^Reference staleness window: [0-9]+/{print $NF; exit}' docs/plans/<slug>/AGENTS.md); fi; w=${w:-14}; for f in docs/plans/<slug>/reference-docs/*.md; do if [ -f "$f" ]; then :; else continue; fi; d=$(awk '/^captured: 20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/{print $2; exit}' "$f"); if [ -n "$d" ]; then :; else continue; fi; if date -u -d @0 >/dev/null 2>&1; then e=$(date -u -d "$d" +%s); else e=$(date -u -j -f %Y-%m-%d "$d" +%s 2>/dev/null); fi; if [ -n "$e" ]; then :; else continue; fi; [ $(( $(date -u +%s) - e )) -gt $((w * 86400)) ] && echo "stale reference-doc: $f (captured $d, window ${w}d)"; done'''
ROW_16 = r'''LC_ALL=C; export LC_ALL; ws=docs/plans/<slug>; usage="$ws/resource-usage.md"; if [ ! -f "$usage" ]; then echo "row16: missing ${usage##*/}"; exit 1; fi; skip=0; void=0; td=; tdok=; rec="$ws/resource-usage.prefix"; if [ -L "$rec" ]; then echo "row16: usage prefix: the record is a link; exemption void"; void=1; elif [ -f "$rec" ]; then why=; set -- $(awk 'NR==1{ok+=($0=="Schema: tackle-usage-prefix/1")} NR==2{ok+=($0=="Ledger: resource-usage.md")} NR==3{if($0 ~ /^Bytes: [1-9][0-9]*$/){n=$2; ok++}} NR==4{if(($0 ~ /^SHA-256: [0-9a-f]+$/) && length($2)==64){h=$2; ok++}} NR==5{if(($0 ~ /^Evidence: [0-9a-f]+ [^ ]+$/) && length($2)==40){c=$2; ok++}} NR==6{if(($0 ~ /^Git blob: [0-9a-f]+$/) && length($3)==40){bl=$3; ok++}} NR==7{if($0 ~ /^Decision: D-[0-9]+$/){d=$2; ok++}} END{if(ok==7 && NR==7) print n, h, bl, d, c}' "$rec"); if [ "$#" -ne 5 ] ; then why="the record is malformed or lacks its evidence"; elif [ "$(tail -c 1 "$rec"; echo x)" != "$(printf '\nx')" ]; then why="the record is malformed or lacks its evidence"; else n=$1; h=$2; bl=$3; d=$4; ac=$5; p=$(sed -n '5s/^Evidence: [0-9a-f]* //p' "$rec"); size=$(wc -c < "$usage"); size=$((size + 0)); if awk -v n="$n" -v s="$size" 'BEGIN{exit !((length(n) > length(s)) + ((length(n) == length(s)) && (n "" > s "")))}'; then why="it is longer than the ledger"; fi; fi; if [ -z "$why" ]; then if td=$(mktemp -d "${TMPDIR:-/tmp}/tackle-row16.XXXXXX"); then :; else td=; fi; if [ -n "$td" ] && [ -d "$td" ] && [ ! -L "$td" ]; then tdok=1; else why="no temporary directory could be created"; td=; fi; fi; if [ -z "$why" ]; then head -c "$n" "$usage" > "$td/p"; if [ "$(tail -c 1 "$td/p"; echo x)" != "$(printf '\nx')" ]; then why="it does not end at a line boundary"; fi; if sha256sum </dev/null >/dev/null 2>&1; then hs=sha256sum; elif shasum -a 256 </dev/null >/dev/null 2>&1; then hs="shasum -a 256"; else hs=; fi; if sha1sum </dev/null >/dev/null 2>&1; then h1=sha1sum; elif shasum -a 1 </dev/null >/dev/null 2>&1; then h1="shasum -a 1"; else h1=; fi; if [ -z "$why" ] && [ -z "$hs" ]; then why="no sha256 tool"; fi; if [ -z "$why" ] && [ -z "$h1" ]; then why="no sha1 tool"; fi; if [ -z "$why" ]; then got=$($hs < "$td/p"); got=${got%% *}; if [ "$got" != "$h" ]; then why="its sha256 differs from the ledger's first $n bytes"; fi; fi; if [ -z "$why" ]; then { printf 'blob %s\000' "$n"; cat "$td/p"; } > "$td/b"; got=$($h1 < "$td/b"); got=${got%% *}; if [ "$got" != "$bl" ]; then why="its git blob differs from the ledger's first $n bytes"; fi; fi; k=$(awk 'END{print NR}' "$td/p"); fi; if [ "$tdok" = 1 ]; then rm -f "$td/p" "$td/b"; rmdir "$td"; fi; if [ -z "$why" ]; then if [ -f "$ws/decisions.md" ] && A="Approved usage prefix: resource-usage.md $n bytes sha256 $h (adoption commit $ac, $p)." D="## $d" awk 'function trim(x){sub(/^[ \t\r\v\f]+/,"",x); sub(/[ \t\r\v\f]+$/,"",x); return x} function active(x, m,i,a){if(index(x,"⤴") + index(tolower(x),"superseded by")) return 0; m=split(x,seg,"·"); a=0; for(i=2;i<=m;i++) if((trim(seg[i])=="active") + (trim(seg[i])=="✅ active")) a=1; return a} function run(x,c, k){k=0; while(substr(x,k+1,1)==c) k++; return k} {u=$0; sub(/^ /,"",u); sub(/^ /,"",u); sub(/^ /,"",u); if(fc!=""){k=run(u,fc); if((k>=fl) && (substr(u,k+1) ~ /^[[:space:]]*$/)) fc=""; next} c=substr(u,1,1); if(((c==sprintf("%c",96))+(c=="~")) && (run(u,c)>=3)){fc=c; fl=run(u,c); next}} substr($0,1,3)=="## " {s=0; if(($0==ENVIRON["D"]) + (index($0,ENVIRON["D"] " ")==1) + (index($0,ENVIRON["D"] "\t")==1)) s=active($0); next} s && trim($0)==ENVIRON["A"] {f=1} END{exit !f}' "$ws/decisions.md"; then :; else why="decision $d is not an active decision holding the approval line"; fi; fi; if [ -n "$why" ]; then echo "row16: usage prefix: $why; exemption void"; void=1; else skip=$k; fi; fi; if row16_program=$(printf '%b' 'BEGIN { FS=sprintf("%c",124) } function trim(s) { sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); return s } function diag(line,id,msg) { if(line<=skip) return; print "row16: line " line ": " id ": " msg; failed=1 } function reset_record() { recid=""; rectask=""; recrun=""; reckind=""; recfault=""; recobserved=""; recrepair=""; reccheck=""; recresult=""; recclaim=""; recauth="" } function declared(path, line, file, heading, ok, title, prefix, tail, fenced) { if(path !~ /^tasks\\/[A-Za-z0-9._-]+[.]md$/) return 0; file=ws "/" path; heading=0; ok=0; fenced=0; prefix="# Task " wanted_task; while((getline line < file)>0) { title=trim(line); if(substr(title,1,3)=="~~~" \0174\0174 substr(title,1,3)==sprintf("%c%c%c",96,96,96)) { fenced=!fenced; continue }; if(fenced) continue; tail=substr(title,length(prefix)+1); if(substr(title,1,length(prefix))==prefix && (tail=="" \0174\0174 tail ~ /^[[:space:]:-]/)) heading=1; if(title ~ /^[-*+]?[[:space:]]*(\\*\\*)?Escalation(\\*\\*)?:[[:space:]]*declared[[:space:]]*$/) ok=1 }; close(file); return heading && ok } function failed_check(result, check) { if(result!="") return result ~ /exit[[:space:]]*[1-9][0-9]*/ \0174\0174 result ~ /nonzero/ \0174\0174 result ~ /^failed([[:space:];]\0174$)/; return check ~ /exit[[:space:]]*[1-9][0-9]*/ \0174\0174 check ~ /nonzero/ } function flush_record() { if(recid=="" \0174\0174 rectask!=wanted_task \0174\0174 (wanted_id!="" && recid!=wanted_id)) return; if(reckind=="observed-absence") { if(recrun==wanted_run && recobserved!="") absence_seen=1; return }; if(reckind=="declared-capability-escalation") { if(!(recid in seen_event) && !seen_escalation && declared(recauth) && recobserved!="" && recresult!="") { seen_event[recid]=1; seen_escalation=1; supported++ }; return }; if(reckind!="" && reckind!="correction-validation") return; if(recfault=="" \0174\0174 recfault=="n/a" \0174\0174 recobserved=="" \0174\0174 recrepair=="" \0174\0174 reccheck=="" \0174\0174 !failed_check(recresult,reccheck)) return; if(recid in seen_event) return; seen_event[recid]=1; supported++ } function scan_reference(source,verification, path,hash,heading,raw,p,key,value,file,k,fenced) { source=trim(source); verification=trim(verification); if(source=="n/a" && verification!="n/a") source=(index(verification,".md") \0174\0174 index(verification,"/") \0174\0174 substr(verification,1,1)=="[" ? verification : "history.md"); if(source ~ /^\\[[^]]+\\]\\([^)]+\\)$/) { sub(/^\\[[^]]+\\]\\(/,"",source); sub(/\\)$/, "",source) }; hash=index(source,"#"); wanted_id=""; if(hash) { wanted_id=substr(source,hash+1); source=substr(source,1,hash-1); sub(/^event-/,"",wanted_id) }; if(wanted_id=="" && verification!="n/a" && verification !~ /\\// && verification !~ /[.]md/) wanted_id=verification; if(source !~ /^[A-Za-z0-9._\\/-]+$/ \0174\0174 source ~ /^[\\/]/ \0174\0174 source ~ /[.][.]/) return 0; reset_record(); fenced=0; file=ws "/" source; while((getline raw < file)>0) { raw=trim(raw); if(substr(raw,1,3)=="~~~" \0174\0174 substr(raw,1,3)==sprintf("%c%c%c",96,96,96)) { fenced=!fenced; continue }; if(fenced) continue; if(raw ~ /^#[[:space:]]/ \0174\0174 raw ~ /^##[[:space:]]/ \0174\0174 raw ~ /^###[[:space:]]/) { flush_record(); reset_record(); heading=raw; sub(/^#+[[:space:]]+/,"",heading); if(raw ~ /^###[[:space:]]/ && heading ~ /^Event[[:space:]]+/) { sub(/^Event[[:space:]]+/,"",heading); recid=trim(heading) }; continue }; path=index(raw,":"); if(!path) continue; key=tolower(trim(substr(raw,1,path-1))); gsub(/[[:space:]*_-]/,"",key); value=trim(substr(raw,path+1)); if(key=="task" \0174\0174 key=="taskid") { if(rectask!="" && recid!="") { flush_record(); reset_record() }; rectask=value } else if(key=="eventid") { if(recid!="" && recid!=value) { flush_record(); reset_record() }; recid=value } else if(key=="runid") recrun=value; else if(key=="kind") reckind=value; else if(key=="failureid" \0174\0174 key=="fault") recfault=value; else if(key=="observedfailure" \0174\0174 key=="observed") recobserved=value; else if(key=="correction" \0174\0174 key=="repair") recrepair=value; else if(key=="validationcommand" \0174\0174 key=="check") reccheck=value; else if(key=="result") recresult=value; else if(key=="cyclecount" \0174\0174 key=="countedcycle") recclaim=value; else if(key=="authorization") recauth=value }; flush_record(); close(file) } function evidence(source,verification,task,run,k) { wanted_task=task; wanted_run=run; supported=0; absence_seen=0; seen_escalation=0; for(k in seen_event) delete seen_event[k]; scan_reference(source,verification); if(source!="n/a" && (index(verification,".md") \0174\0174 substr(verification,1,1)=="[")) scan_reference(verification,"n/a"); return supported } { line=$0; sub(/^[[:space:]]*/,"",line); if(substr(line,1,1)!="\0174") next; for(i=2;i<=NF;i++) $i=trim($i); if($2=="Point" && NF==10 && $3=="Role" && $4=="Tier" && $5=="Model" && $6=="Effort" && $7=="Tokens in" && $8=="Tokens out" && $9=="Session") { if(v2) diag(NR,"n/a","legacy header after v2"); else legacy=1; next }; if($2=="Run ID") { legacy=0; v2=1; if(NF!=16) diag(NR,"n/a","malformed header"); task_header=($4=="Task"); next }; if($2 ~ /^-+$/) next; if(legacy && NF==10) next; if(NR<=skip) next; if(NF!=16) { diag(NR,"n/a","malformed data row"); next }; id=$2; ev=$3; if(id=="") diag(NR,"n/a","missing Run ID"); else if($4=="") diag(NR,id,task_header?"missing Task":"missing Point"); else if($5=="") diag(NR,id,"missing Role"); if(ev!="start" && ev!="finish" && ev!="observe-incomplete") diag(NR,id,"unknown Event"); if($12!="n/a" && $12 !~ /^[0-9]+$/) diag(NR,id,"missing, invalid, or negative Attempts/Rework"); if($13!="n/a" && $13 !~ /^[0-9]+$/) diag(NR,id,"missing, invalid, or negative Attempts/Rework"); if(id!="" && !(id in seen)) { seen[id]=1; task[id]=$4; role[id]=$5 }; if(id!="" && seen[id] && (task[id]!=$4 \0174\0174 role[id]!=$5)) diag(NR,id,task_header?"Task/Role changed":"Point/Role changed"); if(id!="" && ev=="start") { starts[id]++; if(starts[id]>1) diag(NR,id,"duplicate start"); if($11!="running") diag(NR,id,"invalid start Outcome") }; if(id!="" && ev=="finish") { terminals[id]++; if(terminals[id]>1) diag(NR,id,"duplicate terminal"); if(starts[id]==0) diag(NR,id,"terminal before start"); if($11!="success" && $11!="failed" && $11!="blocked" && $11!="aborted") diag(NR,id,"invalid finish Outcome") }; if(id!="" && ev=="observe-incomplete") { terminals[id]++; if(terminals[id]>1) diag(NR,id,"duplicate terminal"); if(starts[id]==0) diag(NR,id,"terminal before start"); if($11!="incomplete") diag(NR,id,"invalid incomplete Outcome") }; if(id!="" && $12 ~ /^[0-9]+$/) { checks++; checkline[checks]=NR; checkid[checks]=id; checktask[checks]=$4; checkrun[checks]=id; checkcount[checks]=$12+0; checksource[checks]=$15; checkverification[checks]=$14 } } END { for(id in seen) if(starts[id]!=1) diag(NR,id,"start count is not exactly one"); for(i=1;i<=checks;i++) { found=evidence(checksource[i],checkverification[i],checktask[i],checkrun[i]); if(checkcount[i]==0) { if(!absence_seen) diag(checkline[i],checkid[i],"zero Attempts lacks observed absence") } else if(found<checkcount[i]) diag(checkline[i],checkid[i],"Attempts lacks task-linked failed correction or authorized escalation evidence") }; if(failed) exit 1 }'); then awk -v ws="$ws" -v skip="$skip" "$row16_program" "$usage"; st=$?; if [ "$void" = 1 ]; then exit 1; fi; exit "$st"; else exit $?; fi'''
ROW_17 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; history="$ws/history.md"; if [ -f docs/plans/<slug>/plan.md ] && [ "$(sed -n '1p' docs/plans/<slug>/plan.md)" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$ws/task-board.md" ] && grep -Eq '^Schema: tackle-workspace/5$' "$ws/task-board.md"; then :; else echo "migrate first: $ws has no tackle-workspace/5 task-board.md with LF line endings (references/guides/migrate.md)"; exit 1; fi; if [ -f "$history" ]; then :; else echo "row17: missing ${history##*/}"; exit 1; fi; awk -v ws="$ws" -v history="$history" 'BEGIN{FS=sprintf("%c",124); bq=sprintf("%c",96)} function trim(s){sub(/^[[:space:]]+/,"",s); sub(/[[:space:]]+$/,"",s); return s} function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function cell(i,c){c=i ? cells[i] : $0; sub(/^[[:space:]]+/,"",c); sub(/[[:space:]]+$/,"",c); return c} function colof(name,i){for(i=2;i<=ncell;i++) if(cell(i)==name) return i; return 0} function lead(s,c){c=substr(s,1,1); while((c=="*")+(c=="_")+(c=="~")+(c==bq)+(c=="[")+(c=="(")+(c=="<")+(c==">")+(c=="#")+(c=="-")+(c=="+")+(c==" ")){s=substr(s,2); c=substr(s,1,1)}; return s} function isob(s){s=lead(s); return (substr(s,1,2)=="O-")+(substr(s,1,2)=="o-")} function isfence(l,t,c,n,m,tail){t=l; sub(/^ /,"",t); sub(/^ /,"",t); sub(/^ /,"",t); c=substr(t,1,1); if((c==bq)+(c=="~")){n=0; while(substr(t,n+1,1)==c) n++; if(n>=3){m=substr(t,1,n); tail=trim(substr(t,n+1)); if(fence=="") fence=m; else if(substr(fence,1,1)==c && n>=length(fence) && tail=="") fence=""; return 1}}; return fence!=""} function cite(id,where){nc++; cid[nc]=id; cwhere[nc]=where} function scan(s,where,pre,post,tok,last){last=" "; while(match(s,/O-[0-9][0-9]/)){pre=(RSTART>1) ? substr(s,RSTART-1,1) : last; post=substr(s,RSTART+RLENGTH,1); tok=substr(s,RSTART,RLENGTH); last=substr(s,RSTART+RLENGTH-1,1); s=substr(s,RSTART+RLENGTH); if((pre ~ /[A-Za-z0-9_]/)+(post ~ /[A-Za-z0-9_]/)) continue; snap[tok]=1; cite(tok,where)}} function okref(r){if((r=="")+(r=="-")+(r=="n/a")+(r=="none")+(r=="tbd")+(r=="TBD")) return 0; return (index(r,"/")>0)+(index(r,".md")>0)+(r ~ /D-[0-9]/)} {ncell=table_cells($0,cells)} FNR==1{col=0; pend=0; scol=0; rcol=0; pst=0; prf=0; pbo=0; inob=0} pend && cells[2] ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {col=pend} cells[2] ~ /^[[:space:]]*:?-+:?[[:space:]]*$/ {scol=pst; rcol=prf; inob=pbo} $0 ~ /^[[:space:]]*$/ {inob=0} cells[1] !~ /^[[:space:]]*$/ && $0 !~ /^[[:space:]]*<!--/ {inob=0} {pend=0; pst=colof("State"); prf=colof("Reference"); pbo=(tolower(substr(lead(cell(2)),1,10))=="obligation")} cells[2] !~ /[PT]-[A-Za-z0-9]/ && colof("Status"){pend=colof("Status")} cells[1] ~ /^[[:space:]]*$/ && ncell>2 && cells[2] !~ /^[[:space:]]*:?-+:?[[:space:]]*$/ && (inob+isob(cell(2))) {id=cell(2); if(id !~ /^O-[0-9][0-9]$/){print "row17: malformed obligation id in a first cell: " id; next}; if(id in orow){print "row17: duplicate obligation id: " id; next}; orow[id]=1; no++; ordr[no]=id; st=scol ? cell(scol) : ""; rf=rcol ? cell(rcol) : ""; ostate[id]=st; if(!scol) print "row17: " id " is in a table with no State column"; else if(!((st=="Open")+(st=="Discharged")+(st=="Withdrawn"))) print "row17: " id " has a state outside Open, Discharged and Withdrawn: " st; else if((st=="Discharged")+(st=="Withdrawn")){if(!rcol) print "row17: " id " is in a table with no Reference column"; else if(!okref(rf)) print "row17: " id " is " st " without a reference"}; next} cells[2] ~ /[PT]-[A-Za-z0-9]/ && ncell>3 {status=cell(col ? col : 6); if(status=="Complete" && cell(2) ~ /^[PT]-[A-Za-z0-9]+(-[A-Za-z0-9]+)*$/){nt++; tid[nt]=cell(2)}} END{for(k=1;k<=nt;k++){id=tid[k]; path=ws "/reports/" id "-report.md"; seen=0; good=0; bad=0; fence=""; while((getline line < path)>0){seen=1; if(isfence(line)) continue; if(line ~ /^[[:space:]]*([-*+][[:space:]]+)?[*][*]Remains[*][*]:/){v=line; sub(/^[^:]*:/,"",v); v=trim(v); if(v=="none"){good++; continue}; n=split(v,parts,","); ok=(v!=""); for(j=1;j<=n;j++) if(trim(parts[j]) !~ /^O-[0-9][0-9]$/) ok=0; if(ok){good++; for(j=1;j<=n;j++) cite(trim(parts[j]),"the Remains line of " id)} else {bad++; print "row17: " id " has a malformed Remains line: " line}}}; close(path); if(!seen) print "row17: " id " has no report at " path " to carry its Remains line"; else if(!good && !bad) print "row17: " id " has a report without a Remains line"}; fence=""; insnap=0; sl=""; while((getline line < history)>0){if(isfence(line)) continue; if(line ~ /^###[[:space:]]+State snapshot/){insnap=1; sl=""; continue}; if(line ~ /^#/){insnap=0; continue}; if(insnap && sl=="" && line ~ /^[[:space:]]*[-*+][[:space:]]+[*]*Active obligations[*]*:/) sl=line}; close(history); scan(sl,"the newest State snapshot"); for(i=1;i<=nc;i++) if(!(cid[i] in orow)) print "row17: " cid[i] " is cited in " cwhere[i] " but has no row in the obligations table"; for(i=1;i<=no;i++){id=ordr[i]; if(ostate[id]=="Open" && !(id in snap)) print "row17: " id " is Open but missing from the Active obligations line of the newest State snapshot"}}' "$board"'''

ROW_18 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; if [ -f "$ws/plan.md" ] && [ "$(sed -n '1p' "$ws/plan.md")" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$board" ]; then :; else exit 0; fi; if grep -Eq '^Schema: tackle-workspace/5$' "$board"; then :; else echo "row18: migrate first"; exit 1; fi
set -- "$board"; for b in $(awk -v P="$ws/" 'function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function cell(i){return i ? cells[i] : $0} /^```/{f=!f; next} f{next} $0 ~ /^[[:space:]]*[^[:space:]]/ && substr($0,1,1)==sprintf("%c",124) { cell_count=table_cells($0,cells); if (bc==0) { for(i=2;i<cell_count;i++){ c=cell(i); gsub(/^[[:space:]]+/,"",c); gsub(/[[:space:]]+$/,"",c); if (c=="Brief") bc=i } next } c=cell(bc); gsub(/[`[:space:]]/,"",c); if (c ~ /^tasks\/[^\/]+\.md$/) print P c }' "$board"); do if [ -f "$b" ]; then set -- "$@" "$b"; fi; done
awk -v P="$ws/" '
function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n}
function cell(i){return i ? cells[i] : $0}
function trim(s){ gsub(/^[[:space:]]+/,"",s); gsub(/[[:space:]]+$/,"",s); return s }
function closed(t){ return (st[t]=="Complete") + (st[t]=="Skipped") + (st[t]=="Unverifiable") }
function src(x,   k){ if (!((x ~ /^exists[[:space:]]/) + (x ~ /^at[[:space:]]/))) return 0; match(x,/^[a-z]+[[:space:]]+/); k=RLENGTH
  if (match(substr(x,k+1),/^`[A-Za-z0-9_\/.-]+\.[a-z]+(@[^ `@]+)?:[0-9]+(-[0-9]+)? — "[^"]+"`/)) return k+RLENGTH
  if (match(substr(x,k+1),/^`[A-Za-z0-9_\/.-]+\.[a-z]+@[^ `@]+:[0-9]+(-[0-9]+)?` — "[^"]+"/)) return k+RLENGTH
  return 0 }
function producer(name,t) {
  if ((name SUBSEP "n") in prod) { if (prod[name]!=t) dbl[name]=dbl[name] " " t }
  else { prod[name]=t; prod[name SUBSEP "n"]=1 }
}
function anc(a,d,   k,n,i,m,x,y,seen,q,h,parts){
  split("",seen); h=1; n=1; q[1]=d; while (h<=n) { x=q[h]; h++; m=split(dep[x],parts,","); for(i=1;i<=m;i++){ y=trim(parts[i]); if (y=="" ) continue; if (y==a) return 1; if (!(y in seen)) { seen[y]=1; n++; q[n]=y } } } return 0 }
BEGIN{ FS=sprintf("%c",124) }
FNR==1 { inf=0; field=""; comment=0; fencechar=""; fencelen=0 }
FILENAME ~ /task-board\.md$/ {
  if ($0 ~ /^```/) { bf=!bf; next } if (bf) next
  if (substr($0,1,1)!=sprintf("%c",124)) next
  cell_count=table_cells($0,cells)
  if (!hdr) { for(i=2;i<cell_count;i++){ c=trim(cell(i)); if(c=="Task") tc=i; if(c=="Brief") bc=i; if(c=="Depends on") dc=i; if(c=="Status") sc=i } if (tc && bc) hdr=1; next }
  t=trim(cell(tc)); gsub(/[*`]/,"",t); if (t !~ /^T-[0-9]+$/) next
  b=cell(bc); gsub(/[`[:space:]]/,"",b); task[P b]=t; st[t]=trim(cell(sc)); d=cell(dc); gsub(/[`]/,"",d); gsub(/—/,"",d); dep[t]=d; next }
{ t=task[FILENAME] }
{
  line=$0; started=comment
  if (!comment) {
    i=1
    while (i<=length(line) && substr(line,i,1)==" " && i<=3) i++
    ch=substr(line,i,1); run=0
    if ((ch=="`") + (ch=="~")) {
      while (substr(line,i+run,1)==ch) run++
    }
    if (run>=3) {
      if (!inf) { inf=1; fencechar=ch; fencelen=run; next }
      if (ch==fencechar && run>=fencelen && substr(line,i+run) ~ /^[ \t]*$/) { inf=0; next }
    }
  }
  if (inf) next
  opaque_start=0; opaque_end=0
  if (field=="C" && line ~ /^[[:space:]]+[-*+][[:space:]]+`[^`]+`/) {
    s=index(line,"`"); e=index(substr(line,s+1),"`"); p=s+e+1
    while (substr(line,p,1) ~ /[[:space:]]/ && p<=length(line)) p++
    tail=substr(line,p)
    if (k=src(tail)) {
      opaque_start=p; opaque_end=p+k-1
    }
  }
  i=1
  while (i<=length(line)) {
    if (comment) {
      if (substr(line,i,3)=="-->") { comment=0; i+=3 }
      else i++
    } else if (i==opaque_start) { i=opaque_end+1 }
    else if (substr(line,i,4)=="<!--") { comment=1; i+=4 }
    else if (substr(line,i,1)=="`" && index(substr(line,i+1),"`")) {
      i+=index(substr(line,i+1),"`")+1
    } else i++
  }
  if (started) next
}
/^[[:space:]]*[-*+][[:space:]]+[*][*]Detail[*][*]:/ { v=$0; sub(/.*[*][*]Detail[*][*]:[[:space:]]*/,"",v); v=trim(v); detail[t]=v; next }
(t in detail) && (($0 ~ /^[[:space:]]*[-*+][[:space:]]+[*][*]Produces[*][*]:/) + ($0 ~ /^[[:space:]]*[-*+][[:space:]]+[*][*]Consumes[*][*]:/)) { field=($0 ~ /^[[:space:]]*[-*+][[:space:]]+[*][*]Produces[*][*]:/) ? "P" : "C"; has[t,field]=1; rest=$0; if (field=="P") sub(/^[[:space:]]*[-*+][[:space:]]+[*][*]Produces[*][*]:[[:space:]]*/,"",rest); else sub(/^[[:space:]]*[-*+][[:space:]]+[*][*]Consumes[*][*]:[[:space:]]*/,"",rest); rest=trim(rest); if (field=="P" && rest ~ /^`[^`]+`/) { name=substr(rest,2); e=index(name,"`"); name=substr(name,1,e-1); producer(name,t); field="" } else if (rest=="none") { field="" } next }
field!="" && /^[[:space:]]+[-*+][[:space:]]+`[^`]+`/ { line=$0; s=index(line,"`"); line=substr(line,s+1); e=index(line,"`"); name=substr(line,1,e-1); tail=trim(substr(line,e+1));
  if (field=="P") { producer(name,t) }
  else { nc++; cn[nc]=name; ct[nc]=t; ctail[nc]=tail }
  next }
/^[[:space:]]*[-*+][[:space:]]+[*][*]/ { field="" }
/^#/ { field="" }
END {
  for (n in dbl) printf "double producer: %s by %s%s\n", n, prod[n], dbl[n]
  for (i=1;i<=nc;i++) { n=cn[i]; t=ct[i]; x=ctail[i]
    if (k=src(x)) { r=substr(x,k+1); if ((r=="") + (r ~ /^;/) + (r ~ /^ — /)) continue }
    if (x ~ /^from[[:space:]]+T-[0-9]+[[:space:]]+\[[a-z0-9.-]+\]$/) { split(x,w," "); if (index("," dep[t] ",", w[2] " " w[3])==0 && index(dep[t], w[2] " " w[3])==0) printf "consumer without dependency: %s in %s (%s %s)\n", n, t, w[2], w[3]; continue }
    if (x ~ /^from[[:space:]]+T-[0-9]+$/) { split(x,w," "); p=w[2]
      if (!((n SUBSEP "n") in prod)) { printf "missing producer: %s in %s\n", n, t; continue }
      if (prod[n]!=p) { printf "wrong producer: %s in %s names %s, produced by %s\n", n, t, p, prod[n]; continue }
      if (!anc(p,t)) printf "consumer without dependency: %s in %s on %s\n", n, t, p
      continue }
    if (!closed(t)) printf "malformed consume: %s in %s\n", n, t }
  for (t in detail) if (detail[t]!="interface" && detail[t]!="full") printf "invalid detail: %s %s\n", t, detail[t]
  for (f in task) { t=task[f]; if (detail[t]=="interface" && st[t]=="Ready to run") printf "interface brief ready: %s\n", t; if (detail[t]=="full" && !closed(t) && ((!has[t,"P"]) + (!has[t,"C"]))) printf "missing ledger: %s\n", t }
}' "$@"'''
ROW_19 = r'''LC_ALL=C; export LC_ALL; for tackle_lk in docs docs/plans docs/plans/<slug> docs/plans/<slug>/task-board.md; do if [ -L "$tackle_lk" ]; then printf 'linked board refused: %s\n' "$tackle_lk" >&2; exit 2; fi; done; ws=docs/plans/<slug>; board="$ws/task-board.md"; dec="$ws/decisions.md"; if [ -f "$ws/plan.md" ] && [ "$(sed -n '1p' "$ws/plan.md")" = 'Gate: Lite' ]; then exit 0; fi; if [ -f "$board" ]; then :; else exit 0; fi; if grep -Eq '^Schema: tackle-workspace/5$' "$board"; then :; else echo "row19: migrate first"; exit 1; fi; if [ -f "$dec" ]; then :; else exit 0; fi
set -- "$board" "$dec"; for b in $(awk -v P="$ws/" 'function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n} function cell(i){return i ? cells[i] : $0} /^```/{f=!f; next} f{next} substr($0,1,1)==sprintf("%c",124) { cell_count=table_cells($0,cells); if (bc==0) { for(i=2;i<cell_count;i++){ c=cell(i); gsub(/^[[:space:]]+/,"",c); gsub(/[[:space:]]+$/,"",c); if (c=="Brief") bc=i } next } c=cell(bc); gsub(/[`[:space:]]/,"",c); if (c ~ /^tasks\/[^\/]+\.md$/) print P c }' "$board"); do if [ -f "$b" ]; then set -- "$@" "$b"; fi; done
awk -v P="$ws/" '
function table_cells(s,a,   k,n,i,c,p){for(k in a) delete a[k]; p=sprintf("%c",124); n=1; a[n]=""; for(i=1;i<=length(s);i++){c=substr(s,i,1); if(c==p){if(i>1 && substr(s,i-1,1)=="\\") a[n]=substr(a[n],1,length(a[n])-1) p; else a[++n]=""} else a[n]=a[n] c} return n}
function cell(i){return i ? cells[i] : $0}
function trim(s){ gsub(/^[[:space:]]+/,"",s); gsub(/[[:space:]]+$/,"",s); return s }
function open_task(t){ return (st[t]!="Complete") * (st[t]!="Skipped") * (st[t]!="Unverifiable") }
function anc(a,d,   n,i,m,x,y,seen,q,h,parts){ split("",seen); h=1; n=1; q[1]=d; while (h<=n) { x=q[h]; h++; m=split(dep[x],parts,","); for(i=1;i<=m;i++){ y=trim(parts[i]); if (y=="") continue; if (y==a) return 1; if (!(y in seen)) { seen[y]=1; n++; q[n]=y } } } return 0 }
function cites(t,d,   s,i,pre,post){ s=text[t]; while ((i=index(s,d))>0) { pre=(i>1) ? substr(s,i-1,1) : ""; post=substr(s,i+length(d),1); if ((pre !~ /[A-Za-z0-9-]/) && (post !~ /[0-9]/)) return 1; s=substr(s,i+length(d)) } return 0 }
BEGIN{ FS=sprintf("%c",124) }
FNR==1 { inf=0; cur="" }
FILENAME ~ /task-board\.md$/ {
  if ($0 ~ /^```/) { bf=!bf; next } if (bf) next
  if (substr($0,1,1)!=sprintf("%c",124)) next
  cell_count=table_cells($0,cells)
  if (!hdr) { for(i=2;i<cell_count;i++){ c=trim(cell(i)); if(c=="Task") tc=i; if(c=="Brief") bc=i; if(c=="Depends on") dc=i; if(c=="Status") sc=i } if (tc && bc) hdr=1; next }
  t=trim(cell(tc)); gsub(/[*`]/,"",t); if (t !~ /^T-[0-9]+$/) next
  b=cell(bc); gsub(/[`[:space:]]/,"",b); task[P b]=t; onboard[t]=1; st[t]=trim(cell(sc)); d=cell(dc); gsub(/[`]/,"",d); dep[t]=d; next }
FILENAME ~ /decisions\.md$/ {
  if ($0 ~ /^```/) { df=!df; next } if (df) next
  if ($0 ~ /^## D-[0-9]+[[:space:]]/) { cur=$0; sub(/^## /,"",cur); sub(/[[:space:]].*/,"",cur); nd++; dorder[nd]=cur
    if (($0 ~ /superseded by D-[0-9]+/) + ($0 ~ /⤴/)) { by=$0; if (match(by,/superseded by D-[0-9]+/)) { by=substr(by,RSTART+14,RLENGTH-14) } else by="?"; supby[cur]=by } else active[cur]=1
    next }
  if (cur=="") next
  if (($0 ~ /^[*][*]Owner[*][*]:/) + ($0 ~ /^[*][*]Clauses[*][*]:/)) { if (match($0,/[*][*]Owner[*][*]:[[:space:]]*T-[0-9]+/)) { o=substr($0,RSTART,RLENGTH); sub(/.*:[[:space:]]*/,"",o); owner[cur]=o }
    if (index($0,"**Clauses**:")) { c=substr($0,index($0,"**Clauses**:")+12); m=split(c,cl,","); for(i=1;i<=m;i++){ x=trim(cl[i]); if (x ~ /^C[0-9]+$/) { nc[cur]++; clause[cur,nc[cur]]=x } } }
    next }
  if ($0 ~ /^[*][*]Supersedes[*][*]:/) { if (match($0,/D-[0-9]+/)) sup[cur]=substr($0,RSTART,RLENGTH) }
  next }
{ t=task[FILENAME] }
/^```/ { inf=!inf; next } inf { next }
{ text[t]=text[t] "\n" $0 }
/^[[:space:]]*[-*+][[:space:]]+[*][*]Detail[*][*]:[[:space:]]*full[[:space:]]*$/ { full[t]=1 }
/^[[:space:]]*[-*+][[:space:]]+[*][*]C[0-9]+ · / { c=$0; sub(/^[[:space:]]*[-*+][[:space:]]+[*][*]/,"",c); sub(/[[:space:]].*/,"",c); compiled[t,c]=1 }
END {
  for (k=1;k<=nd;k++) { d=dorder[k]; if (!(d in active)) continue; o=owner[d]
    if (o!="") {
      if (!(o in onboard)) { printf "unknown owner: %s %s\n", d, o; continue }
      if (!cites(o,d)) printf "owner brief missing %s: %s\n", d, o
      if (full[o] && open_task(o)) for (i=1;i<=nc[d];i++) if (!((o SUBSEP clause[d,i]) in compiled)) printf "clause not compiled: %s %s %s\n", d, clause[d,i], o
    }
    s=sup[d]; if (((owner[d]!="") + (nc[d]>0)) && s!="" && (s in supby) && supby[s]!="?" && supby[s]!=d) printf "stale supersede: %s supersedes %s (in force: %s)\n", d, s, supby[s]
  }
  for (k=1;k<=nd;k++) { d=dorder[k]; if ((!(d in active)) + (owner[d]=="")) continue
    for (j=k+1;j<=nd;j++) { e=dorder[j]; if ((!(e in active)) + (owner[e]=="") + (owner[e]==owner[d])) continue
      a=owner[d]; b=owner[e]; if ((!open_task(a)) + (!open_task(b)) + anc(a,b) + anc(b,a)) continue
      for (i=1;i<=nc[d];i++) for (m=1;m<=nc[e];m++) if (clause[d,i]==clause[e,m]) printf "seal race: %s %s %s\n", clause[d,i], a, b } }
}' "$@"'''
ROW_20 = r'''LC_ALL=C; export LC_ALL; h=docs/plans/<slug>/history.md; if [ -f "$h" ]; then awk 'function skipped(   t){t=$0; sub(/^[[:space:]]+/,"",t); t=substr(t,1,3); if(cm){if(index($0,"-->")) cm=0; return 1} if(fc){if((t=="```")+(t=="~~~")) fc=0; return 1} if((t=="```")+(t=="~~~")){fc=1; return 1} if(index($0,"<!--")){if(!index($0,"-->")) cm=1; return 1} return 0} {sk=skipped(); if(!sk && index($0,"### State snapshot")==1){start=NR; cnt=0; ib=1; next} if(!sk && ((substr($0,1,3)=="## ")+(substr($0,1,4)=="### "))){ib=0; next} if(ib && $0 ~ /[^[:space:]]/) cnt++} END{if(start && cnt>12) printf "snapshot block over budget: history.md:%d (%d lines > 12)\n", start, cnt}' "$h"; fi; exit 0'''
ROW_21 = r'''LC_ALL=C; export LC_ALL; ws=docs/plans/<slug>; for f in "$ws/history.md" "$ws"/reports/*.md; do if [ -f "$f" ]; then awk -v n="${f#"$ws"/}" 'function skipped(   t){t=$0; sub(/^[[:space:]]+/,"",t); t=substr(t,1,3); if(cm){if(index($0,"-->")) cm=0; return 1} if(fc){if((t=="```")+(t=="~~~")) fc=0; return 1} if((t=="```")+(t=="~~~")){fc=1; return 1} if(index($0,"<!--")){if(!index($0,"-->")) cm=1; return 1} return 0} function found(s,p,   pos,i,a){pos=1; while(pos<=length(s)){i=index(substr(s,pos),p); if(!i) return 0; a=pos+i-1; if(a==1) return 1; if(index(D,substr(s,a-1,1))) return 1; pos=a+1} return 0} BEGIN{D=" " sprintf("%c",9) "`" sprintf("%c",39) sprintf("%c",34) "(="} {if(skipped()) next; if(found($0,"/tmp/")+found($0,"/private/tmp/")) print "session tmp path: " n ":" NR}' "$f"; fi; done; exit 0'''


SLUG = re.compile(r'[a-z0-9][a-z0-9.-]*')
USAGE = 'usage: python3 -I <skill>/scripts/lint.py [--row N] <slug or docs/plans/slug>'
STATUS = {'PASS': 0, 'FAIL': 1, 'ERROR': 2, 'WARN': 3}


def program(number, slug):
    """Row `number`'s program with the slug substituted, as UTF-8 bytes."""
    return globals()['ROW_%02d' % number].replace('<slug>', slug).encode('utf-8')


def verdict(number, code, stdout, stderr):
    """Row `number`'s verdict from its program's exit and streams: PASS, FAIL, WARN or ERROR."""
    if stderr or code not in ((0, 1) if number in (5, 6, 11, 15, 16) else (0,)):
        return 'ERROR'
    if stdout:
        return 'WARN' if number in (8, 13, 15, 20, 21) else 'FAIL'
    if code == 1 if number == 5 else (number == 15 or code == 0):
        return 'PASS'
    return 'ERROR'


def passes(number, code, stdout, stderr):
    return verdict(number, code, stdout, stderr) in ('PASS', 'WARN')


def run_row(number, slug) -> subprocess.CompletedProcess:
    result = subprocess.run(
        [b'sh', b'-c', program(number, slug)], capture_output=True
    )
    if (number not in (2, 3, 18) or result.returncode != 0
            or result.stdout or result.stderr):
        return result

    try:
        workspace = os.getcwd()
        plans = os.path.join(workspace, 'docs', 'plans')
        for path in (os.path.join(workspace, 'docs'), plans):
            if os.path.islink(path):
                raise OSError('symlinked plans ancestor: ' + path)

        member = os.path.join(plans, slug)
        marker = os.path.join(plans, '.initiative-transition')
        if os.path.islink(member):
            raise OSError('symlinked plan: ' + member)
        descriptor = os.path.join(member, 'initiative.json')
        if not (os.path.lexists(descriptor) or os.path.lexists(marker)):
            return result

        initiative = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'initiative.py')
        extension = subprocess.run(
            [sys.executable, '-I', initiative, 'docs/plans/' + slug, '--lint'],
            capture_output=True
        )
    except OSError as exc:
        return subprocess.CompletedProcess(
            result.args, 2, b'', ('lint: %s\n' % exc).encode('utf-8', 'replace')
        )

    if extension.returncode == 1 and extension.stdout and not extension.stderr:
        return subprocess.CompletedProcess(
            result.args, 0, extension.stdout, b''
        )
    return extension


def slug_of(argument):
    """The name `argument` gives: itself, or the last part of a folder's path under ./docs/plans; else None."""
    if '/' not in argument:
        return argument
    if '..' in argument.split('/'):
        return None
    parent, name = os.path.split(os.path.normpath(argument))
    # Only the parent is resolved: the initiative folder may itself be a link.
    if os.path.realpath(parent) != os.path.realpath(os.path.join('docs', 'plans')):
        return None
    return name


def main(argv):
    if argv[1:] == ['--help']:
        print(USAGE)
        return 0
    number = None
    if len(argv) == 4 and argv[1] == '--row' and argv[2].isdigit() and 1 <= int(argv[2]) <= 21:
        number = int(argv[2])
    elif len(argv) != 2:
        print(USAGE, file=sys.stderr)
        return 2
    slug = slug_of(argv[-1])
    if slug is None or not SLUG.fullmatch(slug):
        print('lint: invalid slug %r\n%s' % (argv[-1], USAGE), file=sys.stderr)
        return 2
    if number is not None:
        result = run_row(number, slug)
        sys.stdout.buffer.write(result.stdout)
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(result.stderr)
        sys.stderr.buffer.flush()
        if result.returncode < 0:
            signal.signal(-result.returncode, signal.SIG_DFL)
            os.kill(os.getpid(), -result.returncode)
        return STATUS[verdict(number, result.returncode, result.stdout, result.stderr)]
    silent = 0
    verdicts = []
    for number in range(1, 22):
        result = run_row(number, slug)
        sys.stdout.buffer.write(b'row %d\n' % number + result.stdout)
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(result.stderr)
        sys.stderr.buffer.flush()
        silent += not (result.stdout or result.stderr)
        verdicts.append(verdict(number, result.returncode, result.stdout, result.stderr))
    for number, found in enumerate(verdicts, 1):
        if found != 'PASS':
            print('lint: row %d %s' % (number, found))
    print('lint: %d/21 rows silent' % silent)
    if set(verdicts) <= {'PASS'}:
        return 0
    return 3 if set(verdicts) <= {'PASS', 'WARN'} else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))

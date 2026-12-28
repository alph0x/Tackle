# Roadmap view template

`roadmap_view.py` fills the double-brace slots of the block below. The base styles, theme script and top-bar pieces come from the plan view template.

```html
<!doctype html>
<html lang="{{lang}}">
<head>
{{charset}}
{{viewport}}
{{color}}
<title>Roadmap</title>
<style>
{{base_css}}
.tds-roadmap{--tds-control-h:54px;--tds-pad:16px;--tds-gap:clamp(40px,5vw,72px);--tds-hatch:repeating-linear-gradient(135deg,var(--accent) 0 2px,transparent 2px 5px);--tds-hatch-quiet:repeating-linear-gradient(135deg,var(--line2) 0 2px,transparent 2px 5px);box-sizing:border-box;width:100%;max-width:var(--max);margin-inline:auto;padding:clamp(24px,3vw,40px) var(--gutter) var(--tds-gap);font-family:var(--sans);font-size:16px;line-height:1.45;color:var(--ink)}
.tds-roadmap *,.tds-roadmap *::before,.tds-roadmap *::after{box-sizing:border-box}
.tds-roadmap [hidden]{display:none!important}
.tds-roadmap :is(h1,h2,h3,h4,p,ul,ol,dl,dd){margin:0;padding:0}
.tds-roadmap :is(ul,ol){list-style:none}
.tds-roadmap :is(p,li,dd,h1,h2,h3,h4){overflow-wrap:anywhere;text-wrap:pretty}
.tds-roadmap b,.tds-roadmap strong{font-weight:600}
.tds-roadmap :focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.tds-roadmap :is(section,article){scroll-margin-top:calc(var(--top) + 24px)}
.tds-intro{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);gap:12px 40px;align-items:end;margin-bottom:28px}
.tds-title{font-size:clamp(36px,5vw,64px);font-weight:600;line-height:1;letter-spacing:-.03em}
.tds-lead{max-width:62ch;font-size:18px;color:var(--ink2)}
.tds-h2{font-size:clamp(24px,2.4vw,32px);font-weight:600;line-height:1.15;letter-spacing:-.015em}
.tds-h3{font-size:20px;font-weight:600;line-height:1.25}
.tds-h4{font-size:18px;font-weight:600;line-height:1.25}
.tds-control{display:flex;align-items:center;gap:10px;width:100%;height:var(--tds-control-h);margin:0;padding:0 var(--tds-pad);border:0;border-radius:0;background:var(--surface);color:var(--ink);font:500 16px/1.2 var(--sans);text-align:left}
.tds-control-label{flex:none;color:var(--mut);font-weight:400}
.tds-button{justify-content:center;width:auto;border:1px solid var(--edge);text-decoration:none;white-space:nowrap;cursor:pointer;transition:background-color .15s,color .15s}
.tds-button:hover{background:var(--bg2)}
.tds-button:disabled{color:var(--mut);cursor:default;background:var(--surface)}
.tds-button--primary{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.tds-button--primary:hover{background:var(--select);border-color:var(--select);color:var(--bg)}
.tds-toolbar{position:sticky;top:var(--top);z-index:5;display:grid;grid-template-columns:minmax(0,1fr) 224px 250px auto auto;gap:1px;border:1px solid var(--edge);background:var(--line)}
.tds-toolbar .tds-button{border:0}
.tds-toolbar :focus-visible{outline-offset:-3px}
.tds-search-input{flex:1;min-width:0;width:100%;height:100%;padding:0;border:0;background:transparent;color:var(--ink);font:500 16px/1.2 var(--sans);appearance:none;outline:0}
.tds-search-input::placeholder{color:var(--mut);opacity:1;font-weight:400}
.tds-search:focus-within{outline:3px solid var(--accent);outline-offset:-3px}
.tds-roadmap .tds-search-input:focus-visible{outline:0}
.tds-select{position:relative;min-width:0}
.tds-select-button{cursor:pointer}
.tds-select-button:hover,.tds-select-button[aria-expanded='true']{background:var(--bg2)}
.tds-select-value{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tds-chevron{flex:none;width:9px;height:9px;margin-top:-5px;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(45deg);transition:transform .15s}
.tds-select-button[aria-expanded='true'] .tds-chevron{margin-top:5px;transform:rotate(225deg)}
.tds-options{position:absolute;top:calc(100% + 1px);left:-1px;z-index:6;width:max(calc(100% + 2px),290px);max-height:min(60vh,420px);overflow:auto;border:1px solid var(--edge-strong);background:var(--surface)}
.tds-option{display:flex;align-items:center;gap:12px;min-height:44px;padding:8px var(--tds-pad);cursor:pointer}
.tds-option+.tds-option{border-top:1px solid var(--line)}
.tds-option-text{flex:1}
.tds-option-count{color:var(--mut);font-variant-numeric:tabular-nums}
.tds-option[aria-selected='true']{font-weight:600}
.tds-option.is-current{background:var(--select);color:var(--bg)}
.tds-option.is-current .tds-option-count{color:inherit}
.tds-option.is-current .tds-mark{background-color:var(--surface)}
.tds-option.is-current .tds-mark--done{background-color:var(--accent)}
.tds-mark{display:inline-block;flex:none;width:14px;height:14px;border:1.5px solid var(--line2)}
.tds-mark--done{border-color:var(--accent);background:var(--accent)}
.tds-mark--check{border-color:var(--accent);background-image:var(--tds-hatch)}
.tds-mark--proposed{border-style:dashed;border-radius:50%}
.tds-mark--decision{transform:rotate(45deg) scale(.8);border-color:var(--accent)}
.tds-mark--risk{border-color:var(--accent);border-radius:50%;background-image:radial-gradient(circle,var(--accent) 0 2.5px,transparent 3px)}
.tds-mark--all{border-width:4px 0;height:12px}
.tds-result.tds-announcement{position:absolute;width:1px;height:1px;min-height:0;margin:0;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.tds-result{min-height:24px;margin-top:10px;color:var(--ink2)}
.tds-empty{display:grid;justify-items:start;gap:12px;margin-top:20px;padding:24px;border:1px dashed var(--line2);background:var(--surface)}
.tds-section{margin-top:var(--tds-gap)}
.tds-section--route{margin-top:24px}
.tds-section-head{display:flex;flex-wrap:wrap;align-items:end;justify-content:space-between;gap:12px 32px;margin-bottom:18px}
.tds-key{display:flex;flex-wrap:wrap;gap:6px 20px;color:var(--ink2);font-size:15px}
.tds-key li{display:flex;align-items:center;gap:8px}
.tds-route{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))}
.tds-station{position:relative;display:flex;flex-direction:column;min-width:0;padding:0 var(--tds-pad) 16px;border:1px solid transparent;transition:background-color .15s}
.tds-station:hover{background:var(--bg2)}
.tds-track{display:flex;align-items:center;gap:3px;height:20px;margin:16px 0 14px}
.tds-track::before{content:'';flex:1;height:3px;background:repeating-linear-gradient(to right,transparent 0 1.5625%,var(--line2) 1.5625% 4.6875%,transparent 4.6875% 6.25%)}
@media print,screen and (min-width:600px) {
  .tds-station:not(.tds-station--active) .tds-track{margin-inline:calc(-1 * var(--tds-pad) - 1px)}
  .tds-station:nth-child(2) .tds-track::before{clip-path:inset(0 0 0 6.25%)}
  .tds-station:last-child .tds-track::before{clip-path:inset(0 6.25% 0 0)}
}
@media screen and (min-width:600px) and (max-width:959px) {
  .tds-station:nth-child(2) .tds-track::before{clip-path:inset(0 6.25%)}
  .tds-station:nth-child(3) .tds-track::before{clip-path:inset(0 0 0 6.25%)}
}
@media(forced-colors:active) {
  .tds-track::before{background:none;border-top:3px dashed CanvasText}
}
.tds-station--active .tds-track::before{display:none}
.tds-track i{flex:1;height:20px;border:1.5px solid var(--line2);background:var(--surface)}
.tds-track .is-done{border-color:var(--accent);background:var(--accent)}
.tds-track .is-check{border-color:var(--accent);background-image:var(--tds-hatch)}
.tds-station-status{color:var(--ink2)}
.tds-station--active .tds-station-status{color:var(--accent-ink);font-weight:600}
.tds-station-name{margin-top:2px;font-size:20px;font-weight:600;line-height:1.2}
.tds-station-name a{color:inherit;text-decoration:none}
.tds-station-name a::after{content:'';position:absolute;inset:0}
.tds-roadmap .tds-station-name a:focus-visible{outline:0}
.tds-station-name a:focus-visible::after{outline:3px solid var(--accent);outline-offset:-3px}
.tds-station-version{display:block;font-size:clamp(34px,3.6vw,52px);line-height:1.05;letter-spacing:-.035em;font-variant-numeric:tabular-nums}
.tds-station-goal{margin-top:12px}
.tds-station-gap{margin:8px 0 16px;color:var(--ink2);font-size:15px}
.tds-effort{margin-top:auto}
.tds-effort-value{font-size:15px;font-weight:600}
.tds-station-cue{margin-top:12px;color:var(--accent-ink);font-weight:600;text-decoration:underline;text-underline-offset:4px;text-decoration-thickness:1px}
.tds-js .tds-station.is-selected{z-index:1;margin-bottom:-1px;border-color:var(--edge-strong);border-bottom-color:var(--surface);background:var(--surface)}
.tds-station.is-selected .tds-station-cue{color:var(--ink);text-decoration:none}
.tds-station.is-dim>*:not(.tds-station-name){opacity:.6}
.tds-lens{display:grid;gap:20px}
.tds-panel{display:flex;flex-direction:column;min-width:0;border:1px solid var(--edge-strong);background:var(--surface)}
.tds-panel--proposed{border-style:dashed}
.tds-panel-head{display:flex;align-items:center;justify-content:space-between;gap:16px 32px;padding:20px var(--tds-pad)}
.tds-panel-head p{max-width:72ch;margin-top:4px;color:var(--ink2)}
.tds-panel-head .tds-button{flex:none}
.tds-roadmap .tds-panel-head h3:focus-visible{outline-offset:4px}
.tds-cells{display:flex;flex:1;gap:1px;border-block:1px solid var(--line);background:var(--line)}
.tds-cell{display:flex;flex:1 1 0;flex-direction:column;gap:10px;min-width:0;padding:var(--tds-pad);background:var(--surface);container-type:inline-size;font-size:15px}
.tds-cell-state{display:flex;align-items:center;gap:8px;color:var(--ink2)}
.tds-cell>p>b{display:block;color:var(--accent-ink)}
.tds-cell-effort{margin-top:auto;padding-top:6px;font-weight:600}
.tds-units{--tds-step:9px;display:block;width:calc(var(--tds-n)*var(--tds-step));max-width:100%;height:9px;margin-top:8px;background:repeating-linear-gradient(90deg,var(--ink2) 0 7px,transparent 7px 9px)}
@container (min-width:360px) {
  .tds-h4{font-size:24px}
  .tds-cell>p,.tds-cell-effort{font-size:17px}
}
.tds-facts{display:flex;gap:1px;background:var(--line)}
.tds-fact{flex:1 1 0;min-width:0;padding:var(--tds-pad);background:var(--bg2)}
.tds-fact dt{color:var(--ink2)}
.tds-fact dd{color:var(--ink2);font-size:15px}
.tds-fact strong{display:block;margin-bottom:4px;color:var(--ink);font-size:18px;line-height:1.25}
.tds-note{max-width:90ch;margin-top:14px;color:var(--ink2);font-size:15px}
.tds-gates{border-top:1px solid var(--edge)}
.tds-gate{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr);gap:20px 40px;align-items:center;padding:22px 0;border-bottom:1px solid var(--line)}
.tds-gate p{max-width:58ch;margin-top:4px;color:var(--ink2)}
.tds-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))}
.tds-steps li{position:relative;padding:26px 12px 0 0}
.tds-steps li::before{content:'';position:absolute;top:7px;left:0;right:0;border-top:2px dashed var(--line2)}
.tds-steps li:last-child::before{display:none}
.tds-steps li::after{content:'';position:absolute;top:0;left:0;width:16px;height:16px;border:2px solid var(--line2);background:var(--bg)}
.tds-steps .is-done::before{border-top-style:solid;border-color:var(--accent)}
.tds-steps .is-done::after{border-color:var(--accent);background:var(--accent)}
.tds-steps .is-next::after{border-color:var(--accent);background-image:var(--tds-hatch)}
.tds-steps b,.tds-steps span{display:block}
.tds-steps span{color:var(--ink2);font-size:15px}
.tds-ledgers{display:flex;gap:40px}
.tds-ledger{flex:1 1 0;min-width:0}
.tds-ledger ul{margin-top:10px;border-top:1px solid var(--edge)}
.tds-ledger li{padding:14px 0;border-bottom:1px solid var(--line)}
.tds-ledger b,.tds-ledger span{display:block}
.tds-ledger span{color:var(--ink2)}
.tds-inventories{margin-top:36px}
.tds-inventories details{border:1px solid var(--line);background:var(--surface)}
.tds-inventories details+details{margin-top:-1px}
.tds-inventories summary{min-height:var(--tds-control-h);padding:15px var(--tds-pad);font-weight:600;cursor:pointer}
.tds-inventories summary:hover{background:var(--bg2)}
.tds-inventories details>:not(summary){margin-inline:var(--tds-pad)}
.tds-inventories li{padding:10px 0;border-top:1px solid var(--line)}
::highlight(tds-match){background-color:var(--accent-soft);color:var(--ink)}
@keyframes tds-reveal {
  from{opacity:0;transform:translateY(8px)}
}
@media screen {
  .tds-roadmap .is-out{display:none!important}
  .tds-js .tds-lens:not(.is-filtering) .tds-panel:not(.is-selected){display:none}
  .tds-js .tds-panel.is-selected>*{animation:tds-reveal .28s ease-out}
}
@media screen and (min-width:1280px) {
  .tds-js .tds-lens:not(.is-filtering) .tds-panel{grid-area:1/1}
  .tds-js .tds-lens:not(.is-filtering) .tds-panel:not(.is-selected){display:flex;visibility:hidden}
  .tds-js :is(section,article){scroll-margin-top:calc(var(--top) + var(--tds-control-h) + 24px)}
}
@media screen and (min-width:1500px) {
  body{--max:none;--gutter:clamp(56px,3.5vw,96px)}
}
@media screen and (max-width:1279px) {
  .tds-toolbar{position:relative;top:auto;grid-template-columns:repeat(4,minmax(0,1fr))}
  .tds-search{grid-column:1/-1}
  .tds-cells{flex-wrap:wrap}
  .tds-cell{flex-basis:300px}
  .tds-station-version{font-size:clamp(32px,4vw,44px)}
}
@media screen and (max-width:959px) {
  .tds-intro,.tds-gate{grid-template-columns:minmax(0,1fr)}
  .tds-toolbar{grid-template-columns:repeat(2,minmax(0,1fr))}
  .tds-route{grid-template-columns:repeat(2,minmax(0,1fr))}
  .tds-js .tds-station.is-selected{margin-bottom:0;border-bottom-color:var(--edge-strong)}
  .tds-lens{margin-top:16px}
  .tds-facts,.tds-ledgers{flex-direction:column}
  .tds-ledgers{gap:32px}
}
@media screen and (max-width:599px) {
  .tds-select{grid-column:1/-1}
  .tds-options{width:calc(100% + 2px)}
  .tds-toolbar .tds-button{padding-inline:8px}
  .tds-route{grid-template-columns:minmax(0,1fr)}
  .tds-track{margin-top:8px}
  .tds-station-version{font-size:40px}
  .tds-panel-head{flex-direction:column;align-items:stretch}
  .tds-cell{flex-basis:100%}
  .tds-steps{grid-template-columns:minmax(0,1fr)}
  .tds-steps li{min-height:58px;padding:0 0 12px 30px}
  .tds-steps li::before{top:0;bottom:0;left:7px;right:auto;border-top:0;border-left:2px dashed var(--line2)}
  .tds-steps .is-done::before{border-left:2px solid var(--accent)}
}
@media (prefers-reduced-motion:reduce) {
  .tds-roadmap *,.tds-roadmap *::before,.tds-roadmap *::after{animation:none!important;transition:none!important}
}
@media (forced-colors:active) {
  .tds-mark,.tds-track i,.tds-units,.tds-option.is-current{outline:2px solid Highlight;outline-offset:-2px}
}
@media print {
  @page{size:A4 landscape;margin:11mm}
  :root{color-scheme:light!important}
  body>header{position:static!important}
  .tds-roadmap{max-width:none;padding:0;font-size:10pt;--tds-gap:8mm;--tds-pad:3mm;print-color-adjust:exact;-webkit-print-color-adjust:exact}
  .tds-roadmap .tds-toolbar,.tds-roadmap .tds-result,.tds-roadmap .tds-empty,.tds-roadmap .tds-station-cue,.tds-roadmap .tds-panel-head .tds-button{display:none!important}
  .tds-intro{margin-bottom:6mm}
  .tds-title{font-size:28pt}
  .tds-lead{font-size:11pt}
  .tds-h2{font-size:17pt}
  .tds-h3{font-size:12pt}
  .tds-roadmap .tds-h4{font-size:11pt}
  .tds-roadmap :is(.tds-cell,.tds-cell>p,.tds-cell-effort,.tds-key,.tds-note,.tds-station-gap,.tds-effort-value,.tds-fact dd,.tds-steps span){font-size:9pt}
  .tds-station-version{font-size:26pt}
  .tds-js .tds-station.is-selected{margin:0;border-color:transparent;background:none}
  .tds-station.is-dim>*:not(.tds-station-name){opacity:1}
  .tds-lens{display:block;margin-top:5mm}
  .tds-panel{display:block;margin-bottom:6mm;background:none}
  .tds-panel-head{padding:3mm}
  .tds-cells{flex-wrap:wrap;gap:0;background:none}
  .tds-cell{flex:1 1 41mm;border-right:1px solid var(--rule-print);container-type:normal}
  .tds-facts{gap:0;background:none}
  .tds-fact{background:none;border-right:1px solid var(--rule-print)}
  .tds-fact strong{font-size:11pt}
  .tds-gate{padding:4mm 0}
  .tds-route,.tds-cell,.tds-fact,.tds-gate,.tds-ledger li,.tds-inventories li{break-inside:avoid}
  .tds-section-head,.tds-panel-head,.tds-roadmap :is(h2,h3,h4),.tds-inventories summary{break-after:avoid}
  .tds-inventories details::details-content{display:block;content-visibility:visible;block-size:auto;opacity:1}
}
.tds-horizon{container-type:inline-size;box-sizing:border-box;width:100%;max-width:var(--max);margin-inline:auto;padding:clamp(4rem,10vw,9rem) var(--gutter) 0;scroll-margin-top:var(--top);color:var(--ink);font-family:var(--sans)}
.tds-horizon *,.tds-horizon *::before{box-sizing:border-box}
.tds-horizon__inner{min-width:0;overflow-wrap:break-word}
.tds-horizon h2,.tds-horizon h3,.tds-horizon p{margin:0}
.tds-horizon__open{display:grid;gap:clamp(1.75rem,4cqi,3.5rem)}
.tds-horizon__title{max-width:11ch;font-size:clamp(2.75rem,11.5cqi,9.5rem);font-weight:600;line-height:.98;letter-spacing:-.035em;text-wrap:balance}
.tds-horizon__lead{max-width:34rem;font-size:clamp(1.125rem,2cqi,1.5rem);line-height:1.5;color:var(--ink2);text-wrap:pretty}
.tds-horizon__thread{--tds-horizon-step:0cqi;margin-top:clamp(3rem,7cqi,6rem)}
.tds-horizon__turn{position:relative;padding:0 0 clamp(3rem,7cqi,6rem) clamp(1.25rem,3cqi,2.5rem);border-inline-start:2px solid var(--accent)}
.tds-horizon__turn h3{max-width:15ch;font-size:clamp(1.75rem,5cqi,4.25rem);font-weight:500;line-height:1.06;letter-spacing:-.025em;text-wrap:balance}
.tds-horizon__turn p{max-width:35rem;margin-top:clamp(1rem,2cqi,1.5rem);font-size:clamp(1.0625rem,1.6cqi,1.25rem);line-height:1.6;color:var(--ink2);text-wrap:pretty}
.tds-horizon__close{position:relative;isolation:isolate;overflow:hidden;overflow:clip;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;min-height:clamp(26rem,50cqi,40rem);padding:4rem clamp(0rem,4cqi,3rem) clamp(2rem,5cqi,4rem);border-bottom:2px solid var(--accent);text-align:center}
.tds-horizon__close::before{content:'';position:absolute;z-index:-1;bottom:0;left:-35%;width:170%;aspect-ratio:2/1;border-radius:50% 50% 0 0/100% 100% 0 0;background:var(--accent-soft)}
.tds-horizon__question{max-width:17ch;font-size:clamp(2rem,5.6cqi,4.75rem);font-weight:600;line-height:1.05;letter-spacing:-.03em;text-wrap:balance}
.tds-horizon .tds-horizon__note{max-width:32rem;margin-top:1.5rem;font-size:1.0625rem;line-height:1.5;color:var(--ink2);text-wrap:balance}
.tds-horizon__links{display:flex;flex-wrap:wrap;justify-content:center;gap:.25rem 2rem;margin-top:1.25rem}
.tds-horizon__links a{display:inline-flex;align-items:center;min-height:44px;color:var(--ink);font-size:1.0625rem;font-weight:600;text-decoration:underline;text-decoration-color:var(--accent);text-decoration-thickness:2px;text-underline-offset:.35em}
.tds-horizon__links a:hover{color:var(--accent-ink);text-decoration-thickness:3px}
.tds-horizon__links a:focus-visible{outline:3px solid var(--select);outline-offset:4px}
@container (min-width:44rem) {
  .tds-horizon__lead{justify-self:end;width:min(100%,34rem)}
  .tds-horizon__thread{--tds-horizon-step:16cqi}
  .tds-horizon__turn:nth-child(2){margin-inline-start:var(--tds-horizon-step)}
  .tds-horizon__turn:nth-child(n+3){margin-inline-start:calc(var(--tds-horizon-step)*2)}
  .tds-horizon__turn:nth-child(-n+3):not(:first-child){padding-top:clamp(2rem,4cqi,3.5rem)}
  .tds-horizon__turn:nth-child(2)::before,.tds-horizon__turn:nth-child(3)::before{content:'';position:absolute;top:0;inset-inline-start:calc(var(--tds-horizon-step)*-1 - 2px);width:calc(var(--tds-horizon-step) + 2px);border-top:2px solid var(--accent)}
  .tds-horizon__close::before{left:4%;width:92%}
}
@supports (animation-timeline:view()) {
  @media screen and (prefers-reduced-motion:no-preference) {
    .tds-horizon__close{view-timeline:--tds-horizon-rise block}
    .tds-horizon__close::before{animation:tds-horizon-rise linear both;animation-timeline:--tds-horizon-rise;animation-range:entry 0% entry 100%}
  }
}
@keyframes tds-horizon-rise {
  from{transform:translateY(45%)}
  to{transform:none}
}
@media (forced-colors:active) {
  .tds-horizon__close::before{border:1px solid CanvasText;background:Canvas}
}
@media print {
  .tds-horizon{color-scheme:light;padding:2rem 0 0;color:var(--black)}
  .tds-horizon__title{font-size:36pt}
  .tds-horizon__title em,.tds-horizon__lead,.tds-horizon__turn p,.tds-horizon .tds-horizon__note,.tds-horizon__links a{color:var(--black)}
  .tds-horizon__turn{padding-bottom:1.5rem;break-inside:avoid}
  .tds-horizon__turn h3{font-size:20pt;break-after:avoid}
  .tds-horizon__close{min-height:0;padding:2rem 0 1rem;border-color:var(--rule-print);break-inside:avoid}
  .tds-horizon__close::before{display:none}
  .tds-horizon__question{font-size:24pt}
}
@media print {
  body>main#main[data-view="roadmap"]{display:block!important}
  .tds-panel,.tds-ledger,.tds-horizon__turn{break-inside:avoid}
  .tds-horizon{break-before:page}
  .tds-horizon__links{display:none}
}
@media print {
  .topbar,.skip,.foot a{display:none!important}
  html,body{background:var(--white)!important;color:var(--graphite-900)!important}
  .tds-roadmap{--bg:var(--white);--surface:var(--white);--tds-gap:5mm;--tds-pad:2.4mm;line-height:1.25}
  .tds-cell,.tds-fact,.tds-panel-head{padding:2.5mm}
  .tds-roadmap .tds-cell p,.tds-roadmap .tds-cell .tds-cell-effort{margin-top:1.5mm}
  .tds-route{margin-bottom:3mm}
  .tds-panel{margin-bottom:4mm}
  .tds-panel-head p{margin-top:1mm}
  .tds-gate,.tds-ledger li{padding:2.2mm 0}
  .tds-inventories{break-before:page;margin:0}
  .tds-inventories summary{min-height:auto;padding:2mm 3mm}
  .tds-inventories ul{columns:2;column-gap:6mm;margin:0}
  .tds-inventories li{padding:1.25mm 0;font-size:9pt}
  .tds-horizon,.tds-horizon__inner{padding:0;margin:0;max-width:none}
  .tds-horizon__open{display:block}
  .tds-horizon__title{max-width:none;font-size:32pt}
  .tds-horizon__lead{margin:5mm 0;max-width:70ch;font-size:14pt}
  .tds-horizon__thread{display:block;margin:6mm 0}
  .tds-horizon__turn{display:grid;grid-template-columns:1fr 2fr;align-items:start;gap:8mm;padding:4mm 0;min-height:0}
  .tds-horizon__turn h3{font-size:15pt}
  .tds-horizon__turn p{font-size:11pt;margin:0}
  .tds-horizon__close{padding-top:4mm}
  .tds-horizon__question{font-size:19pt}
  .foot{font-size:9pt;padding:3mm 0}
}
@media print {
  .tds-inventories li{padding:.82mm 0;line-height:1.18}
  .tds-inventories details{break-inside:avoid}
  .tds-horizon__turn{padding-inline-start:4mm}
  .tds-horizon__open .tds-horizon__lead{margin-top:6mm;justify-self:start;width:100%}
  .tds-panel{zoom:.84}
  .tds-gate{padding-block:1.5mm}
  .tds-section-head{margin-bottom:3mm}
  .tds-inventories{break-before:page}
}
.tds-print-brief{display:none}
@media print {
  .tds-print-brief{display:block;margin-top:10mm}
  .tds-print-brief .tds-facts{margin-top:4mm}
  .tds-print-brief .tds-note{margin-top:5mm}
  .tds-lens{break-before:auto}
  .tds-key{display:none!important}
  .tds-station.is-dim>*{opacity:1!important}
  ::highlight(tds-match){background:transparent;color:inherit}
}
.tds-budget{display:flex;position:relative;align-items:stretch;height:14px;margin-block:9px 4px;background:var(--bg2);outline:1px solid var(--line2);outline-offset:-1px}
.tds-budget i:first-child{width:var(--low);background:var(--ink)}
.tds-budget i:nth-child(2){width:var(--band);background:var(--tds-hatch);border-right:1px solid var(--accent)}
.tds-station--active .tds-budget i:nth-child(2){display:none}
.tds-budget i:last-child{position:absolute;inset:0 0 0 90%;border-left:1px solid var(--mut);background:var(--tds-hatch-quiet)}
.tds-effort-value{display:flex;justify-content:space-between;gap:4px;flex-wrap:wrap;font-variant-numeric:tabular-nums}
.tds-effort-value span{font-weight:400;color:var(--ink2)}
.tds-budget-key,.tds-budget-key span,.tds-window{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.tds-budget-key{gap:10px 18px;color:var(--ink2);font-size:14px;margin:16px 0}
.tds-budget-key i{width:22px;height:12px;background:var(--ink)}
.tds-budget-key span:nth-of-type(2) i{background:var(--tds-hatch)}
.tds-budget-key span:last-child i{background:var(--tds-hatch-quiet)}
.tds-window{justify-content:flex-end;gap:12px;margin-bottom:12px}
.tds-window span{font:600 13px var(--mono);font-variant-numeric:tabular-nums}
.tds-window button{width:auto;border:1px solid var(--line2)}
.tds-roadmap .tds-route{grid-template-columns:repeat(var(--per,4),minmax(0,1fr))}
.tds-station .tds-track::before{clip-path:none}
.tds-route .tds-station:not(.tds-station--active) .tds-track::before{clip-path:inset(0 var(--end,0%) 0 var(--begin,0%))}
.tds-station.row-first,.tds-station--active+.tds-station{--begin:6.25%}
.tds-station.row-last{--end:6.25%}
.tds-station-version{font-size:clamp(32px,3vw,44px)}
.tds-station-name{font-size:18px}
.tds-option-text{overflow-wrap:anywhere}
.tds-toolbar .tds-options{max-height:min(48vh,380px)}
@media screen {
  .tds-station.off-page{display:none}
  .tds-window[hidden]{display:none}
  .tds-roadmap:not(.tds-js) .tds-route{grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr))}
  .tds-roadmap:not(.tds-js) .tds-station{border-bottom-color:var(--line)}
}
@media screen and (max-width:599px) {
  .tds-window{justify-content:space-between;gap:4px}
  .tds-window button{font-size:14px;padding-inline:8px}
  .tds-window span{font-size:12px}
  .tds-station:not(.tds-station--active) .tds-track::before{clip-path:none!important}
}
@media print {
  .tds-window,.tds-roadmap .tds-route{display:none!important}
  .tds-print-route{display:table;width:100%;border-collapse:collapse;font-size:9pt}
  .tds-print-route td,.tds-print-route th{border-bottom:1px solid var(--rule-print);padding:1.25mm 2mm;text-align:left}
  .tds-print-route tr{break-inside:avoid}
  .tds-print-route td:first-child{white-space:nowrap}
  .tds-print-route td:last-child{white-space:nowrap;text-align:right}
  .tds-print-brief{margin-top:4mm}
  .tds-budget-key{display:none}
  .tds-panel{break-inside:avoid}
  .tds-panel .tds-cell{flex-basis:36mm}
}
@media screen {
  .tds-print-route{display:none}
}
@media screen and (min-width:1120px) {
  .tds-budget-key{float:left;min-height:54px;margin:0}
  .tds-window{margin-top:12px}
  .tds-route{clear:both}
}
@media screen {
  .tds-station .tds-effort{padding-top:10px}
  .tds-station .tds-station-cue{margin-top:8px}
}
@media print {
  .tds-print-brief{break-before:page}
  .tds-print-brief+.tds-lens{break-before:auto}
}
.tds-collection{container-type:inline-size;margin-top:64px;color:var(--ink);font-family:var(--sans);overflow-wrap:break-word}
.tds-collection *,.tds-collection *::before,.tds-collection *::after{box-sizing:border-box}
.tds-collection .tc-head{display:grid;gap:14px;padding:18px 0 32px;border-top:1px solid var(--accent)}
.tds-collection .tc-head h2{margin:0;font:800 clamp(38px,8cqi,96px)/.95 var(--sans);letter-spacing:-.04em;color:var(--ink)}
.tds-collection .tc-head .tc-lead{max-width:none;margin:0;font:800 clamp(21px,2.6cqi,32px)/1.12 var(--sans);letter-spacing:-.02em;color:var(--ink)}
.tds-collection .tc-head .tc-note{max-width:64ch;margin:0;font-size:16px;line-height:1.55;color:var(--ink2)}
.tds-collection .tc-set{margin:0;padding:0;border:1px solid var(--edge-strong);background:var(--surface);color:var(--ink)}
.tds-collection .tc-set+.tc-set{margin-top:32px}
.tds-collection .tc-obligations{color-scheme:dark;background:var(--bg);border-color:var(--line2)}
.tds-collection .tc-intro{min-width:0;padding:20px 16px 28px;background-image:linear-gradient(var(--grid) 1px,transparent 1px),linear-gradient(90deg,var(--grid) 1px,transparent 1px);background-size:32px 32px}
.tds-collection .tc-figure{max-width:none;margin:0 0 24px;color:var(--ink)}
.tds-collection .tc-figure b{display:block;font:800 clamp(104px,20cqi,232px)/.82 var(--sans);letter-spacing:-.065em;font-variant-numeric:tabular-nums}
.tds-collection .tc-figure span{display:block;margin-top:18px;padding-top:9px;border-top:1px solid var(--accent);font:500 13px/1.4 var(--mono);color:var(--accent-ink)}
.tds-collection .tc-intro h3{max-width:20ch;margin:0;font:800 clamp(25px,3.3cqi,42px)/1.05 var(--sans);letter-spacing:-.03em;text-wrap:balance;color:var(--ink)}
.tds-collection .tc-intro .tc-why{max-width:52ch;margin:14px 0 0;font-size:16px;line-height:1.5;color:var(--ink2)}
.tds-collection .tc-ledger{min-width:0;border-top:1px solid var(--accent)}
.tds-collection .tc-ledger details{margin:0;border:0;border-top:1px solid var(--line2);background:transparent}
.tds-collection .tc-ledger details:first-child{border-top:0}
.tds-collection .tc-ledger summary{position:relative;display:grid;grid-template-columns:minmax(0,1fr);gap:8px;min-height:44px;padding:20px 52px 20px 16px;list-style:none;cursor:pointer;font-weight:400;color:var(--ink)}
.tds-collection .tc-ledger summary::-webkit-details-marker{display:none}
.tds-collection .tc-ledger summary::after{content:'+';position:absolute;top:18px;right:16px;width:24px;font:400 24px/1 var(--mono);text-align:center;color:var(--accent-ink)}
.tds-collection .tc-ledger details[open]>summary::after{content:'−'}
.tds-collection .tc-ledger summary:hover{background:var(--bg2)}
.tds-collection .tc-ledger summary:focus-visible{outline:2px solid var(--accent);outline-offset:-3px}
.tds-collection .tc-ledger details[open]>summary{box-shadow:inset 0 1px 0 var(--accent)}
.tds-collection .tc-name{min-width:0;font:800 clamp(20px,2.1cqi,27px)/1.12 var(--sans);letter-spacing:-.02em;text-wrap:balance}
.tds-collection .tc-reason{min-width:0;max-width:54ch;font-size:15px;line-height:1.45;color:var(--ink2)}
.tds-collection .tc-count{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;font:500 13px/1.3 var(--mono);color:var(--ink)}
.tds-collection .tc-count i{display:block;flex:none;width:calc(var(--n)*8px);height:16px;background:repeating-linear-gradient(90deg,var(--accent) 0 2px,transparent 2px 8px)}
.tds-collection .tc-ledger ul{margin:0;padding:0 16px 20px;list-style:none}
.tds-collection .tc-ledger li{position:relative;margin:0;padding:12px 0 12px 26px;border:0;border-top:1px solid var(--line);font-size:16px;line-height:1.45;color:var(--ink);list-style:none}
.tds-collection .tc-ledger li::before{content:'';position:absolute;left:0;top:calc(12px + .72em);width:14px;height:1px;background:var(--accent)}
@media screen {
  @container (min-width:800px) {
    .tds-collection .tc-head{grid-template-columns:minmax(0,7fr) minmax(0,5fr);column-gap:40px;align-items:end;padding-bottom:40px}
    .tds-collection .tc-head h2{grid-row:1 / 3}
    .tds-collection .tc-intro{padding:28px 28px 36px}
    .tds-collection .tc-obligations{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr)}
    .tds-collection .tc-obligations .tc-ledger{border-top:0;border-left:1px solid var(--accent)}
    .tds-collection .tc-fixes .tc-intro{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);column-gap:28px;align-items:end}
    .tds-collection .tc-fixes .tc-figure{margin:0}
    .tds-collection .tc-ledger summary{padding:24px 72px 24px 28px}
    .tds-collection .tc-ledger summary::after{top:24px;right:28px}
    .tds-collection .tc-ledger ul{padding:0 28px 28px}
    .tds-collection .tc-fixes summary{grid-template-columns:minmax(0,5fr) minmax(0,5fr) 132px;column-gap:28px;align-items:start}
    .tds-collection .tc-fixes .tc-count{flex-direction:column;align-items:flex-start}
    .tds-collection .tc-fixes ul{margin-left:calc((100% - 28px)*5/12)}
  }
}
@page tds-inventories{size:A4 landscape;margin:9mm}
@media print {
  .tds-collection{page:tds-inventories;container-type:normal;color-scheme:light;margin:0;color:var(--black)}
  .tds-collection .tc-head{display:grid;grid-template-columns:42mm 62mm minmax(0,1fr);gap:4mm;align-items:end;padding:1.5mm 0 2mm;break-after:avoid}
  .tds-collection .tc-head h2{grid-row:auto;font-size:19pt;color:var(--black)}
  .tds-collection .tc-head .tc-lead{font-size:9pt;color:var(--black)}
  .tds-collection .tc-head .tc-note{max-width:none;font-size:7pt;line-height:1.25;color:var(--black)}
  .tds-collection .tc-set{display:block;border:0;border-top:1px solid var(--black);background:var(--white);color:var(--black)}
  .tds-collection .tc-obligations{color-scheme:light}
  .tds-collection .tc-set+.tc-set{margin-top:2.5mm}
  .tds-collection .tc-intro{display:grid;grid-template-columns:42mm 82mm minmax(0,1fr);gap:4mm;align-items:center;padding:1.5mm 0;background:none;break-inside:avoid;break-after:avoid}
  .tds-collection .tc-intro-text{display:contents}
  .tds-collection .tc-figure{display:flex;align-items:center;gap:2mm;margin:0;color:var(--black)}
  .tds-collection .tc-figure b{font-size:25pt;line-height:.9}
  .tds-collection .tc-figure span{margin:0;padding:0;border:0;font-size:6.5pt;color:var(--black)}
  .tds-collection .tc-intro h3{max-width:none;font-size:10pt;color:var(--black)}
  .tds-collection .tc-intro .tc-why{max-width:none;margin:0;font-size:7pt;line-height:1.25;color:var(--black)}
  .tds-collection .tc-ledger{display:block;column-gap:5mm;column-fill:balance;border-top:1px solid var(--accent);-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .tds-collection .tc-obligations .tc-ledger{column-count:3}
  .tds-collection .tc-fixes .tc-ledger{column-count:4}
  .tds-collection .tc-ledger details,.tds-collection .tc-ledger details:first-child{display:block;margin:0;padding:1.5mm 0;border:0;border-bottom:1px solid var(--rule-print);background:none;break-inside:avoid}
  .tds-collection .tc-ledger details::details-content{display:block;content-visibility:visible;block-size:auto;opacity:1}
  .tds-collection .tc-ledger summary{display:block;min-height:0;padding:0;break-after:avoid;color:var(--black)}
  .tds-collection .tc-ledger details[open]>summary{box-shadow:none}
  .tds-collection .tc-ledger summary::after,.tds-collection .tc-ledger details[open]>summary::after{content:none}
  .tds-collection .tc-name{display:block;font-size:8.5pt;line-height:1.1}
  .tds-collection .tc-reason{display:block;max-width:none;margin-top:.6mm;font-size:6.5pt;line-height:1.2;color:var(--black)}
  .tds-collection .tc-count{display:flex;gap:1.5mm;margin-top:.6mm;font-size:6.5pt;color:var(--black)}
  .tds-collection .tc-count i{height:6pt}
  .tds-collection .tc-ledger ul{margin:1mm 0 0;padding:0}
  .tds-collection .tc-ledger li{padding:.55mm 0 .55mm 3.5mm;border-top:1px solid var(--rule-print);font-size:7pt;line-height:1.2;color:var(--black);break-inside:avoid}
  .tds-collection .tc-ledger li::before{top:calc(.55mm + .58em);width:2mm}
}
@media print {
  .tds-collection .tc-ledger details ul{columns:auto}
  .tds-collection .tc-ledger details li{font-size:8pt;line-height:1.22}
}
/* Additions: rules the approved sheet does not cover. */
.tds-roadmap :is(h2,h3,h4,.tds-station-name,.tds-option-text,.tc-name),.tds-horizon :is(h2,h3){min-width:0;max-width:100%;overflow-wrap:break-word;word-break:normal;hyphens:manual}
.tds-horizon__title{max-width:min(100%,11ch)}
.tds-station--active .tds-budget--range i:nth-child(2){display:block}
.tds-cell a,.tds-ledger a{color:var(--accent-ink);overflow-wrap:anywhere}
.tds-ledger p{margin-top:4px}
.tds-ledger .tds-units{display:block}
@media print,screen and (min-width:600px) {
  .tds-roadmap .tds-steps--five{grid-template-columns:repeat(5,minmax(0,1fr))}
}
@media screen and (min-width:960px) {
  .tds-ledgers{flex-wrap:wrap}
  .tds-ledger{flex-basis:260px}
}
@media print {
  .tds-ledgers{display:block;columns:3;column-gap:6mm}
  .tds-roadmap .tds-ledger{margin-bottom:4mm}
  .tds-roadmap .tds-ledger:has(li:nth-child(7)){break-inside:auto}
  .tds-section-head,.tds-panel-head,.tds-collection .tc-head{break-inside:avoid;break-after:avoid-page}
  .tds-roadmap :is(h2,h3,h4){break-after:avoid-page}
  .tds-section-head+*,.tds-panel-head+.tds-cells,.tc-head+.tc-set,.tds-gates>li:first-child,.tds-ledger ul>li:first-child{break-before:avoid-page}
}
.tds-fact .tds-budget:not(.tds-budget--range) i:nth-child(2){display:none}
@media print {
  .tds-roadmap .tds-plan-link{display:none!important}
  .tds-roadmap #pending .tds-ledger li{break-inside:avoid}
  .tds-roadmap #pending .tds-ledger h3{break-inside:avoid;break-after:avoid-page}
  .tds-roadmap #pending .tds-ledger h3::after{content:'';display:block;height:24mm;margin-bottom:-24mm}
}
</style>
</head>
<body>
{{skip}}
<header class="topbar" id="top"><div class="topbar-inner">
{{brand}}
<nav class="nav" aria-label="Roadmap">{{nav}}</nav>
<div class="top-actions"><p class="freshness" id="plan-freshness">{{freshness}}</p>
{{theme_button}}</div>
</div></header>
<p class="static-copy" id="plan-static-copy" role="status" hidden>{{static_copy}}</p>
<main id="main" data-view="roadmap">
{{content}}
</main>
<footer class="foot">{{footer}}</footer>
<script type="application/json" id="roadmap-view-data">{{data}}</script>
<script>
(function () {
  'use strict';
{{base_theme}}
})();
</script>
<script>
(function () {
  'use strict';
  var header = document.querySelector('.topbar');
  function sizeHeader() {
    header.classList.toggle('stacked', window.innerWidth < 1030);
    document.documentElement.style.setProperty('--top', header.offsetHeight + 'px');
  }
  sizeHeader();
  window.addEventListener('resize', sizeHeader);
})();

(function () {
  'use strict';
  var root = document.querySelector('.tds-roadmap');
  if (!root) { return; }
  var ui = JSON.parse(document.getElementById('roadmap-view-data').textContent).ui;

  function one(selector, scope) { return (scope || root).querySelector(selector); }
  function all(selector, scope) {
    return Array.prototype.slice.call((scope || root).querySelectorAll(selector));
  }
  function format(text, values) {
    return text.replace(/\{(\w+)\}/g, function (match, key) { return values[key]; });
  }
  function normalize(text) {
    return String(text || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }
  function words(text) { return String(text || '').split(/\s+/).filter(Boolean); }
  function replaceHash(id) {
    try { window.history.replaceState(null, '', '#' + id); } catch (problem) { /* file pages may refuse */ }
  }

  var toolbar = one('[data-tds-toolbar]');
  var input = one('.tds-search-input');
  var lens = one('[data-tds-lens]');
  var result = one('[data-tds-result]');
  var empty = one('[data-tds-empty]');
  var clearButton = one('[data-tds-clear]', toolbar);
  var state = { q: '', release: '', status: '' };

  var names = {};
  var panels = all('.tds-panel').map(function (element) {
    var link = one('[data-tds-station="' + element.id + '"]');
    var station = link.closest('.tds-station');
    names[element.dataset.release] = element.dataset.name;
    return {
      el: element, link: link, station: station, cue: one('[data-tds-cue]', station),
      context: normalize(station.textContent + ' ' + one('.tds-panel-head', element).textContent)
    };
  });
  var items = all('[data-tds-item]').map(function (element) {
    var releases = words(element.dataset.release);
    var named = releases.map(function (release) { return release + ' ' + (names[release] || ''); });
    return {
      el: element, panel: element.closest('.tds-panel'), release: releases,
      status: words(element.dataset.status),
      text: normalize(element.textContent + ' ' + named.join(' '))
    };
  });

  /* Filtering */
  function filtering() { return Boolean(state.q.trim() || state.release || state.status); }

  function hits(filters) {
    var terms = words(normalize(filters.q));
    function has(text) {
      return terms.every(function (term) { return text.indexOf(term) > -1; });
    }
    var base = items.filter(function (item) {
      return (!filters.release || item.release.indexOf(filters.release) > -1) &&
        (!filters.status || item.status.indexOf(filters.status) > -1);
    });
    var found = base.filter(function (item) { return has(item.text); });
    if (terms.length) {
      panels.forEach(function (panel) {
        function inPanel(item) { return item.panel === panel.el; }
        if (!found.some(inPanel) && has(panel.context)) { found = found.concat(base.filter(inPanel)); }
      });
    }
    return found;
  }

  var opened = [];
  function reveal(matches) {
    opened.forEach(function (details) { details.open = false; });
    opened = [];
    if (!filtering()) { return; }
    var terms = words(normalize(state.q));
    matches.forEach(function (item) {
      var list = [];
      if (terms.length) {
        list = all('details', item.el).filter(function (details) {
          var text = normalize(details.textContent);
          return terms.some(function (term) { return text.indexOf(term) > -1; });
        });
      }
      for (var node = item.el; node && node !== root; node = node.parentElement) {
        if (node.tagName === 'DETAILS') { list.push(node); }
      }
      list.forEach(function (details) {
        if (!details.open) { details.open = true; opened.push(details); }
      });
    });
  }

  function highlight(matches) {
    if (!window.CSS || !CSS.highlights || !window.Highlight) { return; }
    CSS.highlights.delete('tds-match');
    var terms = words(state.q.toLowerCase());
    if (!terms.length) { return; }
    var mark = new Highlight();
    matches.forEach(function (item) {
      var walker = document.createTreeWalker(item.el, NodeFilter.SHOW_TEXT);
      var node;
      function markTerm(term) {
        var text = node.data.toLowerCase();
        for (var at = text.indexOf(term); at > -1; at = text.indexOf(term, at + term.length)) {
          var range = document.createRange();
          range.setStart(node, at);
          range.setEnd(node, at + term.length);
          mark.add(range);
        }
      }
      while ((node = walker.nextNode())) {
        if (node.data.toLowerCase().length === node.data.length) { terms.forEach(markTerm); }
      }
    });
    CSS.highlights.set('tds-match', mark);
  }

  function say(text) {
    result.classList.toggle('tds-announcement', !filtering());
    result.textContent = text;
  }

  function cueText(panel, count) {
    if (!filtering()) {
      return panel.el.classList.contains('is-selected') ? ui.showing_below : ui.explore;
    }
    if (!count) { return ui.no_matches; }
    return format(count === 1 ? ui.match_one : ui.match_many, { n: count });
  }

  function apply() {
    var active = filtering();
    var matches = active ? hits(state) : items;
    var found = new Set(matches);
    items.forEach(function (item) { item.el.classList.toggle('is-out', !found.has(item)); });
    all('[data-tds-group]').forEach(function (group) {
      var kept = items.some(function (item) { return group.contains(item.el) && found.has(item); });
      group.classList.toggle('is-out', active && !kept);
    });
    lens.classList.toggle('is-filtering', active);
    panels.forEach(function (panel) {
      var count = matches.filter(function (item) { return item.panel === panel.el; }).length;
      panel.el.classList.toggle('is-out', active && !count);
      panel.station.classList.toggle('is-dim', active && !count);
      panel.cue.textContent = cueText(panel, count);
    });
    if (active) {
      var first = panels.findIndex(function (panel) { return !panel.el.classList.contains('is-out'); });
      if (first >= 0) { ensureVisible(first); }
    }
    empty.hidden = !active || matches.length > 0;
    clearButton.disabled = !active;
    selects.forEach(function (select) { select.count(); });
    reveal(matches);
    highlight(matches);
    say(active ? format(matches.length === 1 ? ui.across_one : ui.across_many, { n: matches.length }) : ui.full);
    fitTitles();
  }

  /* Titles shrink to fit their width; only then do they wrap between words. */
  var titles = Array.prototype.slice.call(document.querySelectorAll(
    '.tds-roadmap h2, .tds-roadmap h3, .tds-roadmap h4, .tds-station-name, .tds-horizon h2, .tds-horizon h3'));
  function resetTitles() {
    titles.forEach(function (title) { title.style.fontSize = ''; });
  }
  function fitTitles() {
    resetTitles();
    titles.forEach(function (title) {
      if (!title.clientWidth) { return; }
      title.style.overflowWrap = 'normal';
      var size = parseFloat(window.getComputedStyle(title).fontSize);
      while (title.scrollWidth > title.clientWidth + 1 && size > 14) {
        size -= 1;
        title.style.fontSize = size + 'px';
      }
      title.style.overflowWrap = '';
    });
  }

  /* Release window: as many stations as the width allows. */
  var stations = all('.tds-station');
  var windowBar = one('.tds-window');
  var rail = one('.tds-route');
  var start = 0;
  var perPage = 1;

  function showWindow(index) {
    perPage = Math.min(6, Math.max(1, Math.floor(rail.clientWidth / 238)));
    rail.style.setProperty('--per', perPage);
    start = Math.min(Math.max(0, index), Math.max(0, stations.length - perPage));
    stations.forEach(function (station, i) {
      station.classList.toggle('off-page', i < start || i >= start + perPage);
      station.classList.toggle('row-first', i === start);
      station.classList.toggle('row-last', i === start + perPage - 1);
    });
    windowBar.hidden = stations.length <= perPage;
    one('span', windowBar).textContent = format(ui.window, {
      from: start + 1, to: Math.min(start + perPage, stations.length), total: stations.length
    });
    one('[data-page="-1"]').disabled = !start;
    one('[data-page="1"]').disabled = start + perPage >= stations.length;
  }

  function ensureVisible(index) {
    if (index >= 0 && (index < start || index >= start + perPage)) { showWindow(index); }
  }

  /* Panel selection */
  function panelById(id) { return panels.find(function (panel) { return panel.el.id === id; }); }

  function select(id) {
    ensureVisible(panels.findIndex(function (panel) { return panel.el.id === id; }));
    panels.forEach(function (panel) {
      var on = panel.el.id === id;
      panel.el.classList.toggle('is-selected', on);
      panel.station.classList.toggle('is-selected', on);
      if (on) { panel.link.setAttribute('aria-current', 'true'); } else { panel.link.removeAttribute('aria-current'); }
      if (!filtering()) { panel.cue.textContent = on ? ui.showing_below : ui.explore; }
    });
    fitTitles();
  }

  all('button', windowBar).forEach(function (button) {
    button.addEventListener('click', function () {
      var step = Number(button.dataset.page);
      var previous = start;
      showWindow(step > 0 ? start + perPage : Math.floor((start - 1) / perPage) * perPage);
      var index = step > 0 ? Math.min(previous + perPage, stations.length - 1) : previous - 1;
      var panel = panels[index];
      select(panel.el.id);
      replaceHash(panel.el.id);
      if (!filtering()) { say(format(ui.showing, { name: panel.el.dataset.release })); }
      if (button.disabled) { one('[data-page="' + (-step) + '"]').focus({ preventScroll: true }); }
    });
  });

  function clearAll() {
    state.q = state.release = state.status = '';
    input.value = '';
    selects.forEach(function (box) { box.reset(); });
    apply();
  }

  function go(panel) {
    var calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    panel.el.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' });
    one('.tds-h3', panel.el).focus({ preventScroll: true });
  }

  /* Listbox with full keyboard support */
  function createSelect(box) {
    var button = one('button', box);
    var list = one('[role=listbox]', box);
    var value = one('.tds-select-value', box);
    var options = all('[role=option]', list);
    var key = box.dataset.tdsFilter;
    var current = 0;
    var typed = '';
    var timer;

    function mark(index) {
      current = Math.max(0, Math.min(options.length - 1, index));
      options.forEach(function (option, i) { option.classList.toggle('is-current', i === current); });
      button.setAttribute('aria-activedescendant', options[current].id);
      options[current].scrollIntoView({ block: 'nearest' });
    }
    function chosen() {
      return Math.max(0, options.findIndex(function (option) {
        return option.getAttribute('aria-selected') === 'true';
      }));
    }
    function open(index) {
      list.hidden = false;
      button.setAttribute('aria-expanded', 'true');
      mark(index === undefined ? chosen() : index);
    }
    function close() {
      list.hidden = true;
      button.setAttribute('aria-expanded', 'false');
      button.removeAttribute('aria-activedescendant');
    }
    function show(index) {
      options.forEach(function (option, i) { option.setAttribute('aria-selected', String(i === index)); });
      value.textContent = options[index].dataset.label;
    }
    function choose(index) {
      show(index);
      close();
      state[key] = options[index].dataset.value;
      if (key === 'release' && state.release) { select('version-' + state.release); }
      apply();
    }
    function typeAhead(character) {
      clearTimeout(timer);
      typed += normalize(character);
      timer = setTimeout(function () { typed = ''; }, 600);
      if (list.hidden) { open(); }
      var index = options.findIndex(function (option) {
        var text = option.dataset.label + ' ' + one('.tds-option-text', option).textContent;
        return normalize(text).indexOf(typed) > -1;
      });
      if (index > -1) { mark(index); }
    }
    function onKey(event) {
      var pressed = event.key;
      var shut = list.hidden;
      if (event.ctrlKey || event.metaKey) { return; }
      if (pressed === 'Tab') {
        if (!shut) { choose(current); }
      } else if (pressed === 'Escape') {
        if (!shut) { event.preventDefault(); close(); }
      } else if (pressed === 'ArrowDown' || pressed === 'ArrowUp') {
        event.preventDefault();
        if (shut) { open(); }
        else if (pressed === 'ArrowUp' && event.altKey) { choose(current); }
        else { mark(current + (pressed === 'ArrowDown' ? 1 : -1)); }
      } else if (pressed === 'Home' || pressed === 'End') {
        event.preventDefault();
        var edge = pressed === 'Home' ? 0 : options.length - 1;
        if (shut) { open(edge); } else { mark(edge); }
      } else if (pressed === 'Enter' || (pressed === ' ' && !typed)) {
        event.preventDefault();
        if (shut) { open(); } else { choose(current); }
      } else if (pressed.length === 1) {
        event.preventDefault();
        typeAhead(pressed);
      }
    }

    button.addEventListener('click', function () { if (list.hidden) { open(); } else { close(); } });
    button.addEventListener('blur', close);
    button.addEventListener('keydown', onKey);
    list.addEventListener('mousedown', function (event) { event.preventDefault(); });
    list.addEventListener('mousemove', function (event) {
      var index = options.indexOf(event.target.closest('[role=option]'));
      if (index > -1 && index !== current) { mark(index); }
    });
    list.addEventListener('click', function (event) {
      var index = options.indexOf(event.target.closest('[role=option]'));
      if (index > -1) { choose(index); }
    });

    return {
      reset: function () { show(0); close(); },
      count: function () {
        options.forEach(function (option) {
          var filters = { q: state.q, release: state.release, status: state.status };
          filters[key] = option.dataset.value;
          one('.tds-option-count', option).textContent = String(hits(filters).length);
        });
      }
    };
  }

  var selects = all('[data-tds-filter]').map(createSelect);

  input.addEventListener('input', function () { state.q = input.value; apply(); });
  input.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && input.value) {
      event.preventDefault();
      input.value = '';
      state.q = '';
      apply();
    }
  });
  all('[data-tds-clear]').forEach(function (button) {
    button.addEventListener('click', function () { clearAll(); input.focus(); });
  });

  panels.forEach(function (panel) {
    panel.link.addEventListener('click', function (event) {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) { return; }
      event.preventDefault();
      if (filtering() && panel.el.classList.contains('is-out')) { clearAll(); }
      select(panel.el.id);
      replaceHash(panel.el.id);
      if (filtering() || !window.matchMedia('(min-width:1280px)').matches) { go(panel); }
      if (!filtering()) {
        say(format(ui.showing, { name: panel.el.dataset.release + ' ' + panel.el.dataset.name }));
      }
    });
  });

  function fromHash() {
    var panel = panelById(window.location.hash.slice(1));
    if (!panel) { return null; }
    if (filtering()) { clearAll(); }
    select(panel.el.id);
    return panel;
  }
  window.addEventListener('hashchange', function () {
    var panel = fromHash();
    if (panel) { go(panel); }
  });

  /* Printing opens everything and restores it afterwards. */
  var printed = [];
  var screenTitle = '';
  window.addEventListener('beforeprint', function () {
    if (screenTitle) { return; }
    screenTitle = document.title;
    document.title = ui.print_title;
    resetTitles();
    printed = all('details').filter(function (details) { return !details.open; });
    printed.forEach(function (details) { details.open = true; });
  });
  window.addEventListener('afterprint', function () {
    printed.forEach(function (details) { details.open = false; });
    printed = [];
    if (screenTitle) { document.title = screenTitle; }
    screenTitle = '';
    fitTitles();
  });
  one('[data-tds-export]').addEventListener('click', function () { window.print(); });

  root.classList.add('tds-js');
  toolbar.hidden = false;
  result.hidden = false;
  if (panels.length) {
    showWindow(0);
    var initial = panels.find(function (panel) { return panel.el.classList.contains('is-selected'); });
    select((initial || panels[0]).el.id);
  }
  window.addEventListener('resize', function () {
    if (panels.length) {
      showWindow(start);
      ensureVisible(stations.findIndex(function (s) { return s.classList.contains('is-selected'); }));
    }
    fitTitles();
  });
  apply();
  var target = fromHash();
  if (target) { go(target); }
})();
</script>
</body>
</html>
```

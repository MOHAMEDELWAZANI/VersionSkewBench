const scenarios = {
  first:"Coordinateur en premier", last:"Coordinateur en dernier", random:"Ordre aléatoire",
  rollback:"Retour à la V1", legacy:"A2A 0.3 et 1.0", stale:"Carte en cache", inflight:"En pleine tâche"
}
const descriptions = {
  first:"Le coordinateur passe en V2 avant les six autres agents.",
  last:"Les six agents passent en V2 avant le coordinateur.",
  random:"La graine détermine l’ordre de déploiement des sept agents.",
  rollback:"Après son passage en V2, le service de stock revient en V1.",
  legacy:"La collecte utilise A2A 0.3 avec des services en 1.0.",
  stale:"Le coordinateur consulte une ancienne carte du service de stock.",
  inflight:"La version du stock change pendant le traitement d’une commande.",
  demo:"Deux clients tentent d’acheter le dernier ordinateur.",
  stream:"Sélectionnez un agent pour changer sa version pendant le flux."
}
const experiments = {...scenarios, demo:"Deux clients, un ordinateur", stream:"Flux manuel", all:"Banc complet"}
const policies = {none:"Aucun contrôle",protocol:"Protocole seul",card:"Carte et capacités",fallback:"Négociation et repli"}
const agents = {coordinator:"Coordinateur",order:"Commande",inventory:"Stock",picking:"Collecte",routing:"Routage",packing:"Emballage",billing:"Facturation"}
const verdicts = {correct:"Correcte",silent:"Erreur silencieuse",hard:"Échec explicite",blocked:"Bloquée"}
const labels = {...verdicts,confirmed:"Confirmée",invalid:"Invalide",out_of_stock:"Rupture",unchecked:"Sans contrôle",compatible:"Compatible",incompatible:"Incompatible",unsafe:"Risque",fallback:"Repli"}
const problems = {
  "Confirmation and inventory ledger disagree":"La confirmation ne correspond pas à la réservation en stock.",
  "Payment mismatch":"Le paiement ne correspond pas au montant attendu.",
  "Wrong total":"Le total est incorrect.",
  "Wrong pick quantity or priority":"La quantité collectée ou la priorité est incorrecte.",
  "Wrong warehouse zone":"La zone de stockage est incorrecte.",
  "Invalid package":"Le colis est invalide.",
  "Downstream side effects on unconfirmed order":"Des actions ont été exécutées sans confirmation de la commande."
}
const paths = {
  sun:"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.6 1.6m12.8 12.8L20 20M4 20l1.6-1.6M18.4 5.6 20 4",
  moon:"M21 14A9.4 9.4 0 0 1 10 3a9.5 9.5 0 1 0 11 11Z",
  home:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  box:"M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5",
  team:"M12 21v-2a5 5 0 0 0-10 0v2m9-14a4 4 0 1 1-8 0 4 4 0 1 1 8 0M15 3a4 4 0 0 1 0 8m1 3q6 0 6 7",
  chart:"M3 3v18h18M8 16v-5m5 5V5m5 11V8",
  down:"M12 3v13m-5-5 5 5 5-5M3 16v5h18v-5",next:"M9 5l7 7-7 7",prev:"M15 5l-7 7 7 7",
  play:"M6 3l14 9-14 9z",pause:"M7 4v16M17 4v16",close:"M5 5l14 14M19 5 5 19",arrow:"M3 12h17m-6-6 6 6-6 6",
  clock:"M22 12a10 10 0 1 1-10-10q5 0 8 4m0-5v5h-5M12 7v6l4 2",
  adjust:"M2 6h5m5 0h10M2 18h10m5 0h5M12 6a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0m5 12a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0",
  
  alert:"M12 3 2 21h20zM12 9v5m0 3v.3",wave:"M2 12h5l3-9 4 18 3-9h5",stop:"M5 5h14v14H5z"
}
const icon = name=>'<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[name]+'"/></svg>'
const image = (name,cls="")=>'<img alt="" class="'+cls+'" src="'+art[name]+'">'
const escapeText = value=>String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")
const json = value=>'<pre>'+escapeText(JSON.stringify(value,null,2))+'</pre>'
const num = n=>String(n).padStart(2,"0")
const percent = n=> n==null?"—":n.toLocaleString("fr-FR",{maximumFractionDigits:1})+" %"
const list = Object.keys(scenarios)
const app = document.querySelector("#app")
const dialog = document.querySelector("dialog")
const recording = window.replay
const dashboard = sample && /^https?:$/.test(location.protocol) && location.pathname==="/"
const hosted = dashboard || (sample && /^https?:$/.test(location.protocol) && location.pathname==="/interfaces")
const sourceName = sample?"Relecture Docker":"Relecture"
function available(labels, field, rows){
  const keys = new Set(rows.map(r=>r[field]))
  return Object.fromEntries(Object.entries(labels).filter(([key])=>keys.has(key)))
}
const recordedScenarios = available(experiments,"scenario",recording.rows)
function strategies(name){
  return available(policies,"policy",recording.rows.filter(r=>r.scenario===name))
}
let darkWarehouse = true
try {
  darkWarehouse = localStorage.getItem("vsb.warehouse.theme") !== "light"
} catch {}

function toggleTheme(){
  darkWarehouse = !darkWarehouse
  try {
    localStorage.setItem("vsb.warehouse.theme",darkWarehouse?"dark":"light")
  } catch {}
  render()
}
let scenario = recording.rows[0].scenario
let policy = recording.rows[0].policy
let stage = 1, filter = ""
let playing, error = "", live = dashboard
let server = {nodes:{},rows:[],summary:{},total:0,busy:false}
let state, rows, stages, visible

function readState(){
  if(live) return server
  const group = recording.rows.filter(r=>r.scenario===scenario && r.policy===policy)
  stages = [...new Set(group.map(r=>r.stage))]
  if(!stages.includes(stage))stage=stages[0]
  const subset = group.filter(r=>r.stage===stage)
  const nodes = {}
  for(const [name,v] of Object.entries(subset[0].versions)){
    nodes[name]={version:Number(v[1]),protocol:v.split("/")[1],card:recording.cards[name+v]}
  }
  return {rows:subset,scenario,policy,stage,target:subset[0].target,nodes,summary:recording.summary}
}
function button(action,content,cls="",title="",disabled=false){
  return `<button type="button" data-action="${action}" class="${cls}" ${title?'title="'+title+'" aria-label="'+title+'"':""} ${disabled?"disabled":""}>${content}</button>`
}
function select(name,items,value,title){
  return `<select aria-label="${title}" name="${name}">${Object.entries(items).map(([key,label])=>
    `<option value="${key}" ${key===value?"selected":""}>${label}</option>`).join("")}</select>`
}
function badge(value){
  return `<span class="badge ${value}">${labels[value]}</span>`
}
function brand(){
  return '<div class="brand">'+image("mark")+'<span>VersionSkewBench</span></div>'
}
function navigation(){
  return '<nav class="links">'+[["home","Vue d’ensemble"],["box","Commandes"],["team","Agents"],["chart","Comparaison"],["down","Exporter"]].map(([key,title])=>
    button(key,icon(key)+'<span>'+title+'</span>',key==="home"?"current":"",title)).join("")+'</nav>'
}
function source(){
  return button("source",icon(live?"wave":"clock")+(live?"En direct":sourceName),"source","Source des données")
}
function controls(){
  if(live) return `<div class="controls">${button(state.busy?"stop":"config",icon(state.busy?"stop":"play")+(state.busy?"Arrêter":"Lancer un test"),"primary")}
    <small>${state.busy?"En cours · "+escapeText(state.active?.id||"…"):state.total?"Lot terminé":"En attente"} · ${state.total} commandes</small></div>`
  return `<div class="controls">${button("play",icon(playing?"pause":"play")+(playing?"Pause":"Rejouer"),"primary","",stages.length<2)}
    <div class="stepper">${button("prev",icon("prev"),"","Étape précédente",stage===0)}
    <span>Étape ${stage} / ${stages.at(-1)}</span>${button("next",icon("next"),"","Étape suivante",stage===stages.at(-1))}</div>
    ${select("policy",strategies(scenario),policy,"Stratégie")}</div>`
}
function headline(){
  const id = state.scenario
  const index = list.indexOf(id)
  return `<div class="eyebrow">${index===-1?"Expérience":"Scénario "+num(index+1)+" / 07"}${live&&state.policy?" · "+policies[state.policy]+" · Étape "+state.stage:""}</div>
  <h2>${experiments[id]||"Nouveau test"}</h2><p>${descriptions[id]||"Choisissez un scénario et une stratégie pour commencer."}</p>`
}
function node(key){
  const n = state.nodes[key]
  return button("agent:"+key,image(key)+'<span>'+agents[key]+'</span><small class="version'+n?.version+'">'+(n?'V'+n.version+' <i>·</i> A2A '+n.protocol:"Indisponible")+'</small>',"node"+(key===state.target?" updated":""),agents[key],!n)
}
function team(){
  return '<div class="team">'+Object.keys(agents).map(node).join("")+'</div>'
}
function filterMenu(){
  return select("filter",{"":"Tous les verdicts",...verdicts},filter,"Filtrer par verdict")
}
function orders(){
  return `<section class="panel orders" id="orders"><div class="row"><h3>Commandes <span class="count">${visible.length}</span></h3>${filterMenu()}</div>
    <div class="order labels"><span>Client</span><span>Article</span><span>Réponse</span><span>Verdict</span><span>Durée</span><span></span></div>
    ${visible.map((r,i)=>button("order:"+i,`<strong>${escapeText(r.order.id)}</strong><span>${r.order.sku} × ${r.order.qty}</span><span>${labels[r.answer.status]}</span>${badge(r.verdict)}<span>${r.duration_ms.toFixed(1).replace(".",",")} ms</span>${icon("next")}`,"order")).join("")||empty()}</section>`
}
function empty(){
  return '<p class="empty">'+(rows.length?"Aucune commande pour ce verdict.":"Aucune commande enregistrée.")+'</p>'
}
function bars(){
  return `<section class="panel bars"><div class="row"><h3>Score de compatibilité</h3>${button("chart",icon("arrow"),"square","Comparer les stratégies")}</div>
    <p>Commandes correctes en versions mixtes · ${live?"lot actif":"ensemble du lot"}</p>
    ${Object.entries(state.summary).map(([key,s])=>`<div class="bar ${key}"><div class="row"><span>${policies[key]}</span><b>${percent(s.S_pct)}</b></div>
    <div><i style="width:${s.S_pct||0}%"></i></div></div>`).join("")||empty()}</section>`
}
function lower(){
  return '<div class="lower">'+orders()+bars()+'</div>'
}
function warehouse(){
  const themeButton = button("theme",icon(darkWarehouse?"sun":"moon"),"outline theme",darkWarehouse?"Passer au mode clair":"Passer au mode sombre")
  return `<aside>${brand()}${navigation()}<div class="foot">${button("config",icon("adjust")+"<span>Expérience</span>","","Configurer l’expérience")}${source()}</div></aside>
    <main><header><h1>Tableau de bord</h1><div class="tools">${themeButton}${button("config",icon("adjust")+"Configurer","outline")}</div></header>
    <section class="hero"><div>${headline()}${controls()}</div>${image(darkWarehouse?"depot-night":"depot")}</section>
    <div class="row heading"><h3>Les agents <span class="count">${Object.keys(state.nodes).length}</span></h3><small>${state.target&&agents[state.target]?"Mise à jour · "+agents[state.target]:"Versions déployées"}</small></div>
    ${team()}${lower()}</main>`
}
function issueText(problem){
  const match = problem.match(/^Expected (\w+), received (\w+)$/)
  return match?"Résultat attendu · "+labels[match[1]]+" — résultat reçu · "+labels[match[2]]:problems[problem]||escapeText(problem)
}
function detail(r){
  if(!r)return empty()
  const o=r.order
  return `<article><div class="dossier"><div><div class="eyebrow">Commande · ${r.scenario?experiments[r.scenario]:""} · Étape ${r.stage}</div>
    <h2>${escapeText(o.id)} ${badge(r.verdict)}</h2><p>${o.sku} × ${o.qty} &nbsp; · &nbsp; Zone ${o.zone} &nbsp; · &nbsp; ${o.priority==="urgent"?"Urgente":"Normale"} &nbsp; · &nbsp; ${r.duration_ms} ms</p></div>${image("inspect")}</div>
    <div class="facts"><div>Attendu<b>${labels[r.expected.status]}</b></div><div>Reçu<b>${labels[r.answer.status]}</b></div><div>Réservation<b>${r.reservation?r.reservation.sku+" × "+r.reservation.qty:"Aucune"}</b></div></div>
    ${r.issues.length?'<div class="issues">'+r.issues.map(t=>'<div>'+icon("alert")+issueText(t)+'</div>').join("")+'</div>':""}
    ${hosted?investigationPanel(r):""}
    <div class="row"><h3>Journal A2A</h3><small>${policies[r.policy]}</small></div>
    ${(r.answer.trace||[]).map((t,i)=>`<details><summary><span>${num(i+1)}</span>${image(t.agent)}<div><strong>${agents[t.agent]}</strong><small>${escapeText(t.operation||t.wanted)}</small></div>
    <small>${labels[t.decision]||escapeText(t.decision)}</small>${icon("next")}</summary>${json(t)}</details>`).join("")}
    <details><summary>Trace complète · JSON ${icon("next")}</summary>${json(r)}</details></article>`
}
function render(){
  state = readState()
  rows = live?[...state.rows].reverse():state.rows
  visible = rows.filter(r=>!filter||r.verdict===filter)
  const focus = document.activeElement
  const anchor = focus.closest("#app") && (focus.name?'[name="'+focus.name+'"]':focus.dataset.action?'[data-action="'+focus.dataset.action+'"]':"")
  document.body.className=darkWarehouse?"dark":""
  app.innerHTML=warehouse()
  if(error||state.error)app.querySelector("main").insertAdjacentHTML("afterbegin",'<p role="alert">'+escapeText(error||state.error)+'</p>')
  if(anchor)app.querySelector(anchor)?.focus({preventScroll:true})
}
function modal(title,body){
  pause()
  dialog.innerHTML='<div class="row modalTitle"><h3>'+title+'</h3>'+button("close",icon("close"),"square","Fermer")+'</div>'+body
  dialog.showModal()
  dialog.scrollTop=0
}
function config(){
  const choices=live?experiments:recordedScenarios
  const options=live?{...policies,all:"Les quatre stratégies"}:strategies(scenario)
  modal(live?"Nouvelle expérience":"Configurer la relecture",`<form>
    <label>Scénario${select("scenario",choices,scenario,"Scénario")}</label>
    <label>Stratégie${select("strategy",options,policy,"Stratégie")}</label>
    ${live?'<label>Graine<input type="number" name="seed" value="42" required></label>':""}
    <p id="description"></p>
    <button type="submit" class="primary" ${state.busy?"disabled":""}>${live?(state.busy?"Test en cours":"Lancer le test"):"Appliquer"}</button></form>`)
  const form=dialog.querySelector("form")
  form.scenario.onchange=()=>{
    const value=form.scenario.value
    dialog.querySelector("#description").textContent=descriptions[value]||"Les sept scénarios seront exécutés successivement."
    if(live){
      form.strategy.querySelector('[value=all]').disabled=value==="stream"
      if(value==="stream"&&form.strategy.value==="all")form.strategy.value="none"
    }else{
      const selected = form.strategy.value
      form.strategy.replaceChildren(...Object.entries(strategies(value)).map(([key,name])=>
        new Option(name,key,false,key===selected)))
    }
  }
  form.scenario.onchange()
  form.onsubmit=e=>{
    e.preventDefault()
    dialog.close()
    if(live)return send("run",{scenario:form.scenario.value,policy:form.strategy.value,seed:Number(form.seed.value)})
    if(form.scenario.value!==scenario)stage=1
    scenario=form.scenario.value
    policy=form.strategy.value
    render()
  }
}
function comparison(){
  const entries=Object.entries(state.summary)
  const fields={orders:"Commandes",correct:"Correctes",silent:"Erreurs silencieuses",hard:"Échecs explicites",blocked:"Blocages",mixed:"Versions mixtes",mixed_correct:"Correctes en versions mixtes",S_pct:"Score de compatibilité",bad_reservations:"Réservations incorrectes",fallbacks:"Replis",card_reads:"Lectures de cartes",messages:"Messages",mean_recovery_ms:"Reprise moyenne (ms)"}
  modal("Comparer les stratégies",`<p>${live?"Ensemble du lot":recording.rows.length+" commandes enregistrées"}. Le score mesure la part de commandes correctes lorsque plusieurs versions coexistent.</p>
    ${entries.length?'<div class="scroll"><table><thead><tr><th>Mesure</th>'+entries.map(([k])=>'<th>'+policies[k]+'</th>').join("")+'</tr></thead><tbody>'+
    Object.entries(fields).map(([key,label])=>'<tr><td>'+label+'</td>'+entries.map(([,s])=>'<td>'+(key==="S_pct"?percent(s[key]):s[key]??"—")+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>':empty()}`)
}
function agentInfo(key){
  const n=state.nodes[key]
  if(!n)return
  modal(agents[key],`<div class="agentInfo">${image(key)}<div><h2>V${n.version} · A2A ${n.protocol}</h2><p>${n.card.skills.map(s=>escapeText(s.id)).join(" · ")}</p></div></div>
    ${live?button("build:"+key+":"+(3-n.version),"Passer en V"+(3-n.version),"primary","",state.busy&&!state.stream):""}
    <details><summary>Carte de l’agent · JSON ${icon("next")}</summary>${json(n.card)}</details>`)
}
function download(){
  if(live){
    modal("Exporter le lot",state.total&&!state.busy&&!state.error?
      ["traces.json","orders.csv","comparison.csv","dashboard.html"].map(file=>'<a class="outline" download href="/results/'+file+'">'+file+'</a>').join(" "):
      "<p>Les fichiers sont disponibles à la fin d’un test réussi.</p>")
    return
  }
  const a=document.createElement("a")
  a.href=URL.createObjectURL(new Blob([JSON.stringify(recording)],{type:"application/json"}))
  a.download="traces.json"
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
function pause(){
  if(!playing)return
  clearInterval(playing)
  playing=null
  render()
}
function play(){
  if(playing)return pause()
  if(stages.length<2)return
  stage=stages[0]
  playing=setInterval(()=>{
    stage++
    if(stage===stages.at(-1))pause()
    else render()
  },2400)
  render()
}
let lastResponse="",timer,requestId=0
async function poll(){
  clearTimeout(timer)
  const id=++requestId
  try{
    const response=await fetch("/api/state",{cache:"no-store"})
    if(!response.ok)throw Error("HTTP "+response.status)
    const text=await response.text()
    if(id!==requestId)return
    if(lastResponse!==text||error||!live){
      server=JSON.parse(text)
      live=true
      lastResponse=text
      error=""
      render()
    }
  }catch(e){
    if(id!==requestId)return
    error="Connexion au serveur impossible · "+e.message
    render()
  }
  if(id===requestId&&live)timer=setTimeout(poll,state.busy?400:1400)
}
async function send(path,data){
  try{
    const response=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)})
    if(!response.ok)throw Error((await response.json()).error)
    await poll()
  }catch(e){modal("Action impossible","<p>"+escapeText(e.message)+"</p>")}
}
function changeMode(){
  dialog.close()
  filter=""
  if(!live)return poll()
  clearTimeout(timer)
  requestId++
  live=false
  error=""
  render()
}
function handle(action,value,version){
  switch(action){
    case "theme":return toggleTheme()
    case "close":return dialog.close()
    case "source":return modal("Source des données",live?
      "<p>Serveur du projet · 40 dernières commandes au maximum. La relecture laisse le test en cours sur le serveur.</p>"+button("mode","Revenir à la relecture","primary"):
      `<p>${sourceName} · ${recording.rows.length} commandes enregistrées · graine ${recording.seed}. Les commandes affichées correspondent à l’étape sélectionnée.</p>${hosted?button("mode","Passer en direct","primary"):"<p>Pour piloter les services, ouvrez /interfaces sur le serveur du projet.</p>"}`)
    case "mode":return changeMode()
    case "stop":return send("stop",{})
    case "build":dialog.close();return send("build",{name:value,version:Number(version)})
    case "home":return window.scrollTo(0,0)
    case "down":return download()
    case "chart":return comparison()
    case "config":return config()
    case "box":return modal("Journal des commandes",orders())
    case "team":return modal("Les sept agents",team())
    case "agent":return agentInfo(value)
    case "order":return modal("Détail de la commande",detail(visible[Number(value)]))
    case "play":return play()
    case "prev":case "next":pause();stage+=action==="next"?1:-1;break
  }
  render()
}
document.addEventListener("click",e=>{
  const b=e.target.closest("[data-action]")
  if(b)handle(...b.dataset.action.split(":"))
  if(e.target===dialog){
    const rect=dialog.getBoundingClientRect()
    if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)dialog.close()
  }
})
document.addEventListener("change",e=>{
  if(!["filter","policy"].includes(e.target.name))return
  pause()
  if(e.target.name==="filter")filter=e.target.value
  else policy=e.target.value
  render()
  if(dialog.open)modal("Journal des commandes",orders())
})
render()
if(dashboard)poll()

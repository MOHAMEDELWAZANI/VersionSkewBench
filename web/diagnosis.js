function investigationPanel(row) {
  if (live && state.busy) return "<p>Diagnostic disponible à la fin du lot.</p>"
  const run = [live?"latest":"reference",row.scenario,row.policy,row.stage].join("/")
  const key = escapeText(row.order.id)
  return '<section class="investigation" data-run="'+escapeText(run)+'" data-order="'+key+'">'+
    '<h3>Diagnostic de la commande</h3><small>Lecture seule · '+(live?"Dernier lot":"Lot de référence")+' · '+key+'</small>'+
    '<textarea aria-label="Question" maxlength="800" rows="2">Pourquoi cette commande a-t-elle produit ce résultat ?</textarea>'+
    '<div class="tools">'+select("language",{fr:"Français",en:"English"},"fr","Langue du rapport")+
    select("skill",{diagnose_order_failure:"Examiner la commande",diagnose_silent_failure:"Erreur silencieuse",inspect_version_skew:"Versions et cartes",analyze_agent_compatibility:"Compatibilité",compare_compatibility_strategies:"Comparer les stratégies",explain_experiment:"Expliquer le lot",recommend_fallback:"Proposer un repli",generate_diagnostic_report:"Rapport complet"},"diagnose_order_failure","Objectif")+'</div>'+
    '<div class="tools"><button class="primary" data-investigate="rules">Diagnostic local</button>'+
    '<button class="outline" data-investigate="gemini">Interroger Gemini</button>'+
    '<button data-investigate="replay">Relire le dernier rapport</button></div>'+
    '<small>Gemini reçoit la question et des observations ciblées. Les appels peuvent être facturés. En cas d’erreur 503, deux nouvelles tentatives sont possibles.</small>'+
    '<output aria-live="polite"></output></section>'
}

async function diagnosticRequest(data) {
  const response = await fetch("/api/diagnostics",{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)
  })
  const value = await response.json()
  if (!response.ok) throw Error(value.error || "Diagnostic indisponible")
  return value
}

function stockValidation(validation) {
  if (validation?.schema !== "stock_v1") return ""
  const fields = {cause:"Cause",sent_skill:"Opération transmise",protocol:"Protocole A2A",
    reservation:"Réservation",fallback:"Opération de repli",comparison:"Commande avec repli"}
  const failures = validation.mismatches
  const title = validation.accepted
    ? "Conclusion de Gemini vérifiée · Formulation locale"
    : "Conclusion écartée · "+failures.map(k=>fields[k]||"Champs inattendus").join(", ")
  const items = Object.entries(fields).map(([key,label])=>{
    const value = validation.claims[key] ?? "absent ou invalide"
    const state = failures.includes(key)?"à vérifier":"conforme"
    return "<li>"+label+" · "+escapeText(value)+" · "+state+"</li>"
  })
  return "<details><summary>"+escapeText(title)+"</summary><ul>"+items.join("")+"</ul></details>"
}

function showDiagnosis(out,task) {
  const report = task.artifacts[0].parts[0].data
  const names = {recording:"Enregistrement",deterministic:"Règles locales",gemini:"Gemini"}
  const origin = names[report.source]+(report.original_source?" · "+names[report.original_source]:"")
  const reasons = {
    service_unavailable:"Gemini est temporairement indisponible (HTTP 503). Réessayez dans quelques minutes.",
    timeout:"Le délai de réponse de Gemini est dépassé.",
    rate_limit:"Limite de requêtes ou quota Gemini atteint.",
    missing_key:"Clé Gemini absente du service de diagnostic.",
    access_denied:"Accès au modèle refusé.",
    model_unavailable:"Modèle introuvable pour cette configuration.",
    limit:"Budget d’appels ou de jetons atteint.",
    unsupported_claim:"La réponse ne correspond pas au contrat de réservation observé.",
    model_error:"La réponse du modèle n’a pas pu être exploitée."
  }
  const {steps,calls,tokens,retries=0} = report.usage
  const attempts = calls+" tentative"+(calls===1?"":"s")+" Gemini"+
    (retries?" (dont "+retries+" relance"+(retries===1?"":"s")+")":"")
  out.innerHTML='<p class="origin">'+escapeText(origin)+' · '+escapeText(labels[report.verdict]||report.verdict)+'</p>'+
    (report.reason && report.reason!=="rules_selected"?'<p>Repli local · '+escapeText(reasons[report.reason]||report.reason)+'</p>':"")+
    stockValidation(report.validation)+
    [["Diagnostic",report.diagnosis],["Vérification locale",report.verified],
      [report.verified?"Recommandation locale":"Recommandation",report.recommendation],
      [report.verified?"Limites de la comparaison":"Limites",report.limitations]].filter(([,value])=>value).map(
      ([name,value])=>'<p><strong>'+name+'</strong> · '+escapeText(value)+'</p>').join("")+
    '<small>'+escapeText(steps)+' outils · '+escapeText(attempts)+' · '+escapeText(tokens)+' jetons comptés</small>'+
    '<details><summary>Observations MCP</summary>'+json(report.evidence)+'</details>'
  const download = document.createElement("button")
  download.textContent="Télécharger le rapport JSON"
  download.onclick=()=>{
    const file = new Blob([JSON.stringify(task,null,2)],{type:"application/json"})
    const link=document.createElement("a")
    link.href=URL.createObjectURL(file)
    link.download="diagnostic-"+task.id+".json"
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  }
  out.append(download)
}

document.addEventListener("click",async event=>{
  const target=event.target.closest("[data-investigate]")
  if(!target)return
  const box=target.closest(".investigation")
  const out=box.querySelector("output")
  const buttons=box.querySelectorAll("button[data-investigate]")
  const mode=target.dataset.investigate
  const key="vsb.report."+box.dataset.run+"."+box.dataset.order
  const field=name=>box.querySelector('[name="'+name+'"]').value
  if(mode==="gemini"&&!confirm("Envoyer cette question et les observations nécessaires à Gemini ?"))return
  buttons.forEach(b=>b.disabled=true)
  out.textContent="Délégation au diagnostic…"
  try {
    if(mode==="replay"){
      const id=localStorage.getItem(key)
      if(!id)throw Error("Aucun rapport enregistré ici pour cette commande.")
      const previous=await diagnosticRequest({action:"replay",id})
      showDiagnosis(out,previous)
      return
    }
    let task=await diagnosticRequest({action:"start",mode,skill:field("skill"),
      language:field("language"),run_id:box.dataset.run,order_id:box.dataset.order,
      question:box.querySelector("textarea").value.trim()})
    let cancel=false
    while(["submitted","working"].includes(task.status.state)){
      out.innerHTML='<span>Investigation · '+escapeText(task.status.state)+'</span> '
      const stop=document.createElement("button")
      stop.textContent="Annuler"
      stop.onclick=()=>{cancel=true;stop.disabled=true}
      out.append(stop)
      await new Promise(resolve=>setTimeout(resolve,650))
      task=await diagnosticRequest({action:cancel?"cancel":"get",id:task.id})
    }
    if(task.status.state==="canceled"){out.textContent="Investigation annulée.";return}
    if(task.status.state!=="completed")throw Error("Investigation impossible. Vérifiez le lot et le service MCP.")
    showDiagnosis(out,task)
    try{localStorage.setItem(key,task.id)}catch{}
  }catch(error){out.textContent=error.message}
  finally{buttons.forEach(b=>b.disabled=false)}
})

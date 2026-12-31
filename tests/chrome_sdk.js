async function sdkProbe(pythonCard, bridge, clientSdk, serverSdk) {
  const sdk = clientSdk || await import("https://esm.sh/@a2a-js/sdk@1.0.0/client?bundle")
  const old = serverSdk || await import("https://esm.sh/@a2a-js/sdk@0.3.13/server?bundle")
  const results = {client:"@a2a-js/sdk@1.0.0",server:"@a2a-js/sdk@0.3.13",exchanges:[]}
  const handler = new old.JsonRpcTransportHandler({
    async sendMessage({message}) {
      const data = message.parts[0].data
      if (message.role!=="user" || data.skill!=="pick") throw Error("Bad request")
      const pick = {pick:"PK-"+data.order.id,units:data.order.qty}
      return {role:"agent",messageId:"answer-legacy",kind:"message",parts:[{kind:"data",data:pick}]}
    }
  })
  const card = {
    name:"picking",description:"Picking",capabilities:{streaming:false},version:"1.0.0",
    defaultInputModes:["application/json"],defaultOutputModes:["application/json"],
    skills:[{id:"pick",name:"pick",tags:["picking"],description:"Pick an order"}],
    supportedInterfaces:[{url:"https://warehouse.invalid/rpc",protocolBinding:"JSONRPC",protocolVersion:"0.3"}]
  }
  async function send(endpoint, compat, payload, transport) {
    const exchange={compat,agent:endpoint.name}
    results.exchanges.push(exchange)
    const fetchImpl = async (url,init) => {
      exchange.request = JSON.parse(init.body)
      exchange.headers = Object.fromEntries(new Headers(init.headers))
      exchange.response = await transport(exchange.request, exchange.headers)
      return Response.json(exchange.response)
    }
    const rpc = new sdk.JsonRpcTransportFactory({fetchImpl,legacyCompat:{enabled:compat}})
    const factory = new sdk.ClientFactory({transports:[rpc]})
    const client = await factory.createFromAgentCard(endpoint)
    const part={filename:"",mediaType:"application/json",content:{$case:"data",value:payload}}
    const message={messageId:"case-"+results.exchanges.length,role:1,referenceTaskIds:[],extensions:[],parts:[part]}
    try {
      const answer=await client.sendMessage({message})
      exchange.decoded = answer.parts[0].content.value
    } catch (e) {
      exchange.exception=String(e)
    }
    return exchange
  }
  const request={skill:"pick",order:{id:"InteropJS",qty:2}}
  const bad=await send(card,false,request,packet=>handler.handle(packet))
  if(bad.response?.error?.code!==-32601 || !bad.exception)throw Error(JSON.stringify(bad))
  const good=await send(card,true,request,packet=>handler.handle(packet))
  if(good.request.method!=="message/send"||good.decoded?.pick!=="PK-InteropJS"||good.decoded.units!==2)throw Error(JSON.stringify(good))
  const purchase={skill:"fulfill",policy:"fallback",order:{id:"InteropPython",sku:"P17",qty:1,zone:"A",priority:"normal"}}
  const full=await send(pythonCard,false,purchase,bridge || ((packet,headers)=>new Promise(resolve=>{
    window.toPython={packet,headers}
    window.resolvePython=resolve
  })))
  const answer=full.decoded
  if(answer?.status!=="confirmed"||answer.amount!==85000||answer.trace.length!==6)throw Error(JSON.stringify(full))
  const picking=answer.trace.find(item=>item.agent==="picking")
  if(picking?.reply?.pick!=="PK-InteropPython"||picking.protocol!=="0.3")throw Error("Missing legacy step")
  results.pass=true
  return results
}

if (typeof module !== "undefined") module.exports = sdkProbe

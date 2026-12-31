import { createInterface } from "node:readline"
import { writeFile } from "node:fs/promises"
import * as client from "@a2a-js/sdk/client"
import * as server from "a2a-legacy/server"
import sdkProbe from "../tests/chrome_sdk.js"

const input = createInterface({input: process.stdin})
const lines = input[Symbol.asyncIterator]()
const read = async () => JSON.parse((await lines.next()).value)
const deadline = setTimeout(() => process.exit(1), 45000)

async function delegate(packet, headers) {
  process.stdout.write(JSON.stringify({packet,headers}) + "\n")
  return read()
}

try {
  const results = await sdkProbe(await read(), delegate, client, server)
  await writeFile("runs/interop/interop-js.json", JSON.stringify(results,null,2))
} finally {
  input.close()
  clearTimeout(deadline)
}

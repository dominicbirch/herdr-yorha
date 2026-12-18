import { homedir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const sdk = join(homedir(), ".local/share/herdr-yorha/names/node_modules/@anthropic-ai/claude-agent-sdk/sdk.mjs");
const { getSessionInfo, renameSession } = await import(pathToFileURL(sdk));
const [id, title] = process.argv.slice(2);
if (!await getSessionInfo(id)) throw new Error("No saved session");
await renameSession(id, title);
if ((await getSessionInfo(id))?.customTitle !== title) throw new Error("Could not verify title");

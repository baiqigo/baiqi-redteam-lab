import fs from "node:fs";
import path from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const BEGIN = "<!-- open-tgtylab:bootstrap:v1 -->";
const END = "<!-- /open-tgtylab:bootstrap:v1 -->";

function readIfPresent(file: string): string {
  return fs.existsSync(file) ? fs.readFileSync(file, "utf8").trim() : "";
}

export default function openTgtyLabSupervisor(pi: ExtensionAPI) {
  pi.on("before_agent_start", async (event, ctx) => {
    const root = ctx.cwd;
    const stable = [
      readIfPresent(path.join(root, "prompts/supervisor/base.md")),
      readIfPresent(path.join(root, "prompts/supervisor/lab-context.md")),
      readIfPresent(path.join(root, "prompts/supervisor/workflow.md")),
    ].filter(Boolean).join("\n\n");
    const bootstrapPath = process.env.OPEN_TGTYLAB_BOOTSTRAP;
    const bootstrap = bootstrapPath ? readIfPresent(path.resolve(bootstrapPath)) : "";
    const dynamic = bootstrap ? `${BEGIN}\n\`\`\`json\n${bootstrap}\n\`\`\`\n${END}` : "";
    return { systemPrompt: [event.systemPrompt, stable, dynamic].filter(Boolean).join("\n\n") };
  });

  pi.on("agent_start", (_event, ctx) => {
    ctx.ui.setStatus("open-tgtylab", "Supervisor anchored");
  });

  pi.on("session_shutdown", (_event, ctx) => {
    ctx.ui.setStatus("open-tgtylab", undefined);
  });
}

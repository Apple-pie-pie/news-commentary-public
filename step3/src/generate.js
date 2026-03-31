import fs from "node:fs/promises";
import path from "node:path";
import process from "node:process";
import dotenv from "dotenv";

dotenv.config({ path: path.resolve(process.cwd(), "..", "step0", "secrets.env") });
dotenv.config();

function parseArgs(argv) {
  const args = {};
  for (let i = 2; i < argv.length; i += 1) {
    const k = argv[i];
    const v = argv[i + 1];
    if (k.startsWith("--") && v && !v.startsWith("--")) {
      args[k.slice(2)] = v;
      i += 1;
    }
  }
  return args;
}

function nowTag() {
  const d = new Date();
  const pad = (x) => String(x).padStart(2, "0");
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
}

function requiredEnv(name) {
  const value = process.env[name];
  if (!value) {
    throw new Error(`Missing environment variable: ${name}`);
  }
  return value;
}

async function callDeepSeekForPrompts({ article, count }) {
  const apiKey = requiredEnv("DEEPSEEK_API_KEY");
  const baseUrl = process.env.DEEPSEEK_BASE_URL || "https://api.deepseek.com";
  const model = process.env.DEEPSEEK_MODEL || "deepseek-chat";

  const system = [
    "你是一名资深视觉总监与金融编辑。",
    "你的任务是把一篇宏观财经文章拆解成可直接用于文生图的多组提示词。",
    "要求: 风格差异强, 视觉抓眼, 叙事准确, 避免血腥暴力细节。",
    "必须输出严格 JSON, 不要输出多余文本。"
  ].join(" ");

  const user = {
    task: "基于下面文章生成图片创作包",
    requirements: {
      image_count: count,
      language: "zh-CN",
      diversity_dimensions: [
        "视觉风格",
        "构图",
        "色彩脚本",
        "镜头景别",
        "信息密度"
      ],
      must_include_topics: [],
      output_schema: {
        article_title: "string",
        summary_120_cn: "string",
        prompts: [
          {
            id: "number",
            title: "string",
            style: "string",
            prompt: "string",
            negative_prompt: "string"
          }
        ]
      }
    },
    article
  };

  const res = await fetch(`${baseUrl}/chat/completions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${apiKey}`
    },
    body: JSON.stringify({
      model,
      temperature: 0.8,
      response_format: { type: "json_object" },
      messages: [
        { role: "system", content: system },
        { role: "user", content: JSON.stringify(user) }
      ]
    })
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`DeepSeek API failed: ${res.status} ${text}`);
  }

  const data = await res.json();
  const content = data?.choices?.[0]?.message?.content;
  if (!content) {
    throw new Error("DeepSeek API returned empty content");
  }

  let parsed;
  try {
    parsed = JSON.parse(content);
  } catch {
    const start = content.indexOf("{");
    const end = content.lastIndexOf("}");
    if (start >= 0 && end > start) {
      parsed = JSON.parse(content.slice(start, end + 1));
    } else {
      throw new Error("Failed to parse DeepSeek JSON response");
    }
  }

  if (!Array.isArray(parsed.prompts) || parsed.prompts.length === 0) {
    throw new Error("DeepSeek output does not include prompts array");
  }

  return parsed;
}

async function generateWithHuggingFace({ prompt, negativePrompt, outPath, width, height }) {
  const token = requiredEnv("HF_TOKEN");
  const model = process.env.HF_MODEL || "black-forest-labs/FLUX.1-dev";

  const res = await fetch(`https://api-inference.huggingface.co/models/${model}`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      inputs: prompt,
      parameters: {
        negative_prompt: negativePrompt,
        width,
        height
      }
    })
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Hugging Face generation failed: ${res.status} ${text}`);
  }

  const bytes = new Uint8Array(await res.arrayBuffer());
  await fs.writeFile(outPath, bytes);
}

async function generateWithA1111({ prompt, negativePrompt, outPath, width, height }) {
  const baseUrl = process.env.A1111_BASE_URL || "http://127.0.0.1:7860";
  const steps = Number(process.env.A1111_STEPS || 28);
  const cfgScale = Number(process.env.A1111_CFG_SCALE || 6);
  const sampler = process.env.A1111_SAMPLER || "DPM++ 2M Karras";

  const res = await fetch(`${baseUrl}/sdapi/v1/txt2img`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      prompt,
      negative_prompt: negativePrompt,
      width,
      height,
      steps,
      cfg_scale: cfgScale,
      sampler_name: sampler,
      batch_size: 1,
      n_iter: 1
    })
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`A1111 generation failed: ${res.status} ${text}`);
  }

  const data = await res.json();
  const b64 = data?.images?.[0];
  if (!b64) {
    throw new Error("A1111 returned no images");
  }

  const raw = b64.includes(",") ? b64.split(",")[1] : b64;
  await fs.writeFile(outPath, Buffer.from(raw, "base64"));
}

async function generateImage({ prompt, negativePrompt, outPath, width, height }) {
  const backend = (process.env.IMAGE_BACKEND || "hf").toLowerCase();
  if (backend === "hf") {
    return generateWithHuggingFace({ prompt, negativePrompt, outPath, width, height });
  }
  if (backend === "local_a1111") {
    return generateWithA1111({ prompt, negativePrompt, outPath, width, height });
  }
  throw new Error(`Unsupported IMAGE_BACKEND: ${backend}`);
}

async function main() {
  const args = parseArgs(process.argv);
  const textFile = args["text-file"] || "input.txt";
  const count = Number(args.count || process.env.IMAGE_COUNT || 6);
  const width = Number(process.env.IMAGE_WIDTH || 1024);
  const height = Number(process.env.IMAGE_HEIGHT || 1024);

  const article = await fs.readFile(textFile, "utf8");
  const runId = nowTag();
  const outDir = path.join("outputs", runId);
  await fs.mkdir(outDir, { recursive: true });

  console.log(`[1/3] Calling DeepSeek for ${count} diversified prompts...`);
  const promptPack = await callDeepSeekForPrompts({ article, count });
  await fs.writeFile(path.join(outDir, "prompts.json"), JSON.stringify(promptPack, null, 2), "utf8");

  console.log(`[2/3] Generating images via backend: ${process.env.IMAGE_BACKEND || "hf"}`);
  const prompts = promptPack.prompts.slice(0, count);
  for (let i = 0; i < prompts.length; i += 1) {
    const p = prompts[i];
    const filename = `${String(i + 1).padStart(2, "0")}.png`;
    const outPath = path.join(outDir, filename);

    console.log(`  - (${i + 1}/${prompts.length}) ${p.title || `image-${i + 1}`}`);
    await generateImage({
      prompt: p.prompt,
      negativePrompt: p.negative_prompt || "",
      outPath,
      width,
      height
    });
  }

  console.log(`[3/3] Done. Output directory: ${outDir}`);
  console.log(`Prompt package: ${path.join(outDir, "prompts.json")}`);
}

main().catch((err) => {
  console.error("Pipeline failed:", err.message);
  process.exitCode = 1;
});

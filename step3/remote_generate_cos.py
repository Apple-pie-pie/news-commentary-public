import io
import argparse
import json
import os
import re
from datetime import datetime
from typing import Dict, List
from zoneinfo import ZoneInfo

import requests
import torch
from dotenv import load_dotenv
from PIL import Image
from qcloud_cos import CosConfig, CosS3Client


def required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")
    return value


def get_cos_client() -> CosS3Client:
    secret_id = required_env("COS_SECRET_ID")
    secret_key = required_env("COS_SECRET_KEY")
    region = required_env("COS_REGION")
    config = CosConfig(Region=region, SecretId=secret_id, SecretKey=secret_key)
    return CosS3Client(config)


def read_markdown_from_cos(client: CosS3Client, bucket: str, key: str) -> str:
    resp = client.get_object(Bucket=bucket, Key=key)
    return resp["Body"].get_raw_stream().read().decode("utf-8")


def read_text_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def load_deepseek_prompt_parts(md_path: str) -> Dict[str, str]:
    text = read_text_file(md_path)
    marker_system = "## SYSTEM"
    marker_user = "## USER"

    i_system = text.find(marker_system)
    i_user = text.find(marker_user)
    if i_system < 0 or i_user < 0 or i_user <= i_system:
        raise RuntimeError(
            f"Invalid DeepSeek prompt markdown format in {md_path}. "
            "Expected sections: '## SYSTEM' and '## USER'."
        )

    system = text[i_system + len(marker_system):i_user].strip()
    user_template = text[i_user + len(marker_user):].strip()
    if not system or not user_template:
        raise RuntimeError(f"DeepSeek prompt markdown is empty in {md_path}")

    return {"system": system, "user_template": user_template}


def read_json_from_cos(client: CosS3Client, bucket: str, key: str) -> Dict:
    resp = client.get_object(Bucket=bucket, Key=key)
    text = resp["Body"].get_raw_stream().read().decode("utf-8")
    return json.loads(text)


def upload_text_to_cos(client: CosS3Client, bucket: str, key: str, text: str) -> None:
    client.put_object(Bucket=bucket, Key=key, Body=text.encode("utf-8"))


def deepseek_prompt_pack(article_md: str, count: int) -> Dict:
    api_key = required_env("DEEPSEEK_API_KEY")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

    # Always read the built-in prompt template file only.
    prompt_md = os.path.join(os.path.dirname(__file__), "deepseek_prompt.md")
    prompt_parts = load_deepseek_prompt_parts(prompt_md)
    system = prompt_parts["system"]
    user_content = (
        prompt_parts["user_template"]
        .replace("{{IMAGE_COUNT}}", str(count))
        .replace("{{ARTICLE_MD}}", article_md)
    )

    resp = requests.post(
        f"{base_url}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "temperature": 0.8,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
        },
        timeout=180,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]

    try:
        pack = json.loads(content)
    except json.JSONDecodeError:
        start = content.find("{")
        end = content.rfind("}")
        if start < 0 or end <= start:
            raise RuntimeError("DeepSeek returned non-JSON content")
        pack = json.loads(content[start : end + 1])

    prompts = pack.get("prompts", [])
    if not prompts:
        raise RuntimeError("DeepSeek output has no prompts")
    return pack


def load_pipeline(model_id: str):
    from diffusers import ZImagePipeline

    dtype_name = os.getenv("TORCH_DTYPE", "bfloat16").strip().lower()
    if torch.cuda.is_available():
        if dtype_name == "float16":
            dtype = torch.float16
        elif dtype_name == "float32":
            dtype = torch.float32
        else:
            dtype = torch.bfloat16
    else:
        dtype = torch.float32

    hf_token = os.getenv("HF_TOKEN", "").strip()
    kwargs = {
        "torch_dtype": dtype,
        "low_cpu_mem_usage": True,
    }
    if hf_token:
        kwargs["token"] = hf_token

    pipe = ZImagePipeline.from_pretrained(
        model_id,
        **kwargs,
    )

    pipe._using_cpu_offload = False

    if torch.cuda.is_available():
        prefer_gpu_first = os.getenv("PREFER_GPU_FIRST", "1").strip().lower() in {"1", "true", "yes", "on"}
        allow_fallback = os.getenv("ALLOW_CPU_FALLBACK", "1").strip().lower() in {"1", "true", "yes", "on"}
        force_offload = os.getenv("ENABLE_CPU_OFFLOAD", "0").strip().lower() in {"1", "true", "yes", "on"}

        if force_offload:
            pipe.enable_model_cpu_offload()
            pipe._using_cpu_offload = True
        elif prefer_gpu_first:
            try:
                pipe = pipe.to("cuda")
            except (torch.OutOfMemoryError, RuntimeError) as err:
                msg = str(err).lower()
                if allow_fallback and "out of memory" in msg:
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                    pipe.enable_model_cpu_offload()
                    pipe._using_cpu_offload = True
                    print("[info] GPU memory is insufficient; switched to CPU offload fallback.")
                else:
                    raise
        else:
            pipe.enable_model_cpu_offload()
            pipe._using_cpu_offload = True

        # Extra memory saving knobs for limited VRAM.
        pipe.vae.enable_slicing()
        pipe.vae.enable_tiling()

    return pipe


def generate_image_with_retry(pipe, *, prompt: str, negative_prompt: str, width: int, height: int, steps: int, guidance: float, generator):
    allow_fallback = os.getenv("ALLOW_CPU_FALLBACK", "1").strip().lower() in {"1", "true", "yes", "on"}

    try:
        return pipe(
            prompt=prompt,
            negative_prompt=negative_prompt,
            width=width,
            height=height,
            num_inference_steps=steps,
            guidance_scale=guidance,
            generator=generator,
        ).images[0]
    except (torch.OutOfMemoryError, RuntimeError) as err:
        msg = str(err).lower()
        if not (allow_fallback and torch.cuda.is_available() and "out of memory" in msg):
            raise
        if not getattr(pipe, "_using_cpu_offload", False):
            torch.cuda.empty_cache()
            pipe.enable_model_cpu_offload()
            pipe._using_cpu_offload = True
            print("[warn] OOM during generation; retrying with CPU offload fallback.")
            return pipe(
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                num_inference_steps=steps,
                guidance_scale=guidance,
                generator=generator,
            ).images[0]
        raise


def safe_name(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', '_', s).strip('_')


def now_run_id() -> str:
    tz_name = os.getenv("RUN_TIMEZONE", "Asia/Shanghai").strip() or "Asia/Shanghai"
    try:
        now = datetime.now(ZoneInfo(tz_name))
    except Exception:
        now = datetime.now()
    return now.strftime("%Y%m%d-%H%M%S-run")


def key_dir(key: str) -> str:
    return key.rsplit("/", 1)[0] if "/" in key else ""


def env_enabled(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def ensure_multiple_of_16(width: int, height: int) -> tuple[int, int]:
    # Z-Image requires both sides divisible by 16.
    fixed_w = max(16, (width // 16) * 16)
    fixed_h = max(16, (height // 16) * 16)
    return fixed_w, fixed_h


def upload_image_bytes_to_cos(
    client: CosS3Client,
    bucket: str,
    key: str,
    img: Image.Image,
) -> None:
    bio = io.BytesIO()
    img.save(bio, format="PNG")
    bio.seek(0)
    client.put_object(Bucket=bucket, Key=key, Body=bio.getvalue())


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate prompts/images from COS markdown")
    parser.add_argument("--stage", choices=["direct", "prepare", "generate"], default=os.getenv("PIPELINE_STAGE", "direct"))
    parser.add_argument("--run-id", default=os.getenv("RUN_ID", ""))
    parser.add_argument("--prompts-key", default=os.getenv("COS_PROMPTS_KEY", ""))
    return parser


def main():
    load_dotenv()
    args = build_arg_parser().parse_args()

    bucket = required_env("COS_BUCKET")
    input_key = os.getenv("COS_INPUT_KEY", "lasted/lasted.txt").strip()
    if not input_key:
        input_key = "lasted/lasted.txt"

    output_root = os.getenv("COS_OUTPUT_ROOT", "最终结果").strip().strip("/")
    if not output_root:
        output_root = "最终结果"

    output_name_prefix = os.getenv("OUTPUT_NAME_PREFIX", "gen")

    image_count = int(os.getenv("IMAGE_COUNT", "6"))
    width = int(os.getenv("IMAGE_WIDTH", "1024"))
    height = int(os.getenv("IMAGE_HEIGHT", "1024"))
    width, height = ensure_multiple_of_16(width, height)
    steps = int(os.getenv("NUM_INFERENCE_STEPS", "9"))
    guidance = float(os.getenv("GUIDANCE_SCALE", "0.0"))
    seed = int(os.getenv("SEED", "42"))

    model_id = os.getenv("HF_MODEL_ID", "Tongyi-MAI/Z-Image-Turbo")

    cos = get_cos_client()

    run_id = args.run_id.strip() or now_run_id()
    out_prefix = f"{output_root}/{run_id}".strip("/")
    input_dir = key_dir(input_key)
    mirror_to_input_dir = env_enabled("MIRROR_TO_INPUT_DIR", True)

    print(f"[info] stage={args.stage}")
    print(f"[info] mirror_to_input_dir={mirror_to_input_dir}")

    if args.stage == "direct":
        print(f"[info] input_source=cos://{bucket}/{input_key}")
        print("[1/4] Reading markdown from COS latest path...")
        article_md = read_markdown_from_cos(cos, bucket, input_key)

        print("[2/4] Generating prompts via DeepSeek API (in-program, no prompt file)...")
        pack = deepseek_prompt_pack(article_md, image_count)
        prompts: List[Dict] = list(pack.get("prompts", []))[:image_count]
        if not prompts:
            raise RuntimeError("DeepSeek output has no prompts.")

        print("[3/4] Loading model from Hugging Face on remote machine...")
        pipe = load_pipeline(model_id)

        generator_device = "cuda" if torch.cuda.is_available() else "cpu"
        print("[4/4] Generating final images and uploading to COS archive folder...")
        for i, p in enumerate(prompts, start=1):
            title = str(p.get("title") or f"image-{i}")
            prompt = str(p.get("prompt") or "")
            negative_prompt = str(p.get("negative_prompt") or "")

            gen = torch.Generator(generator_device).manual_seed(seed + i)

            image = generate_image_with_retry(
                pipe,
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                steps=steps,
                guidance=guidance,
                generator=gen,
            )

            filename = f"{i:02d}.png"
            key = f"{out_prefix}/{filename}".strip("/")
            upload_image_bytes_to_cos(cos, bucket, key, image)
            print(f"  - uploaded: cos://{bucket}/{key}")

            if mirror_to_input_dir and input_dir:
                mirror_filename = f"{i:02d}.png"
                mirror_key = f"{input_dir}/{mirror_filename}".strip("/")
                upload_image_bytes_to_cos(cos, bucket, mirror_key, image)
                print(f"  - mirrored: cos://{bucket}/{mirror_key}")

        print(f"Done. run_id={run_id}")
        return

    if args.stage == "prepare":
        prompt_key = f"{out_prefix}/prompts_editable.json".strip("/")

        print(f"[info] input_source=cos://{bucket}/{input_key}")
        print("[1/3] Reading markdown from COS latest path...")
        article_md = read_markdown_from_cos(cos, bucket, input_key)

        print("[2/3] Generating editable prompts via DeepSeek API...")
        pack = deepseek_prompt_pack(article_md, image_count)

        print("[3/3] Uploading editable prompts JSON to COS archive folder...")
        upload_text_to_cos(cos, bucket, prompt_key, json.dumps(pack, ensure_ascii=False, indent=2))
        print(f"prompts_key=cos://{bucket}/{prompt_key}")
        print("Edit this prompts file in COS, then run stage=generate.")
        return

    prompts_key = args.prompts_key.strip()
    if not prompts_key:
        raise RuntimeError("Missing COS prompts file key. Set COS_PROMPTS_KEY or pass --prompts-key.")

    print(f"[info] prompts_source=cos://{bucket}/{prompts_key}")
    print("[1/3] Reading edited prompts JSON from COS...")
    pack = read_json_from_cos(cos, bucket, prompts_key)
    prompts: List[Dict] = list(pack.get("prompts", []))[:image_count]
    if not prompts:
        raise RuntimeError("Edited prompts JSON has no prompts.")

    print("[2/3] Loading model from Hugging Face on remote machine...")
    pipe = load_pipeline(model_id)

    out_prefix = key_dir(prompts_key)
    generator_device = "cuda" if torch.cuda.is_available() else "cpu"

    print("[3/3] Generating final images and uploading to COS archive folder...")
    for i, p in enumerate(prompts, start=1):
        title = str(p.get("title") or f"image-{i}")
        prompt = str(p.get("prompt") or "")
        negative_prompt = str(p.get("negative_prompt") or "")

        gen = torch.Generator(generator_device).manual_seed(seed + i)

        image = generate_image_with_retry(
            pipe,
            prompt=prompt,
            negative_prompt=negative_prompt,
            width=width,
            height=height,
            steps=steps,
            guidance=guidance,
            generator=gen,
        )

        filename = f"{i:02d}.png"
        key = f"{out_prefix}/{filename}".strip("/")
        upload_image_bytes_to_cos(cos, bucket, key, image)
        print(f"  - uploaded: cos://{bucket}/{key}")

        if mirror_to_input_dir and input_dir:
            mirror_filename = f"{i:02d}.png"
            mirror_key = f"{input_dir}/{mirror_filename}".strip("/")
            upload_image_bytes_to_cos(cos, bucket, mirror_key, image)
            print(f"  - mirrored: cos://{bucket}/{mirror_key}")

    print("Done. Final images uploaded to COS archive folder.")


if __name__ == "__main__":
    main()

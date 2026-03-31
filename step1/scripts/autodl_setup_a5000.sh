#!/bin/bash
# AutoDL 32GB 显存 HuggingFace 榜单终极配置部署
# 用途：预下载最强模型组合、安装依赖、验证配置

set -e

echo "====== AutoDL 32GB 显存榜单终极配置部署 ======"

# 1. 基础依赖（4bit 量化需要）
echo "[1/5] 安装量化依赖 (bitsandbytes, accelerate)..."
pip install bitsandbytes accelerate -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2. 创建模型缓存目录
MODEL_DIR="$HOME/autodl-tmp/xinwenzaocan/xinwenzaocan-main/data/models"
mkdir -p "$MODEL_DIR"
cd "$MODEL_DIR"

# 3. 预下载聚类 Embedding 模型（gte-Qwen2-7B，MTEB 中文榜 Top3）
echo "[2/5] 下载 Embedding 模型 gte-Qwen2-7B-instruct (~14GB)..."
if [ ! -d "gte-Qwen2-7B-instruct" ]; then
    HF_ENDPOINT=https://hf-mirror.com huggingface-cli download \
        Alibaba-NLP/gte-Qwen2-7B-instruct \
        --local-dir ./gte-Qwen2-7B-instruct \
        --local-dir-use-symlinks False
else
    echo "  已存在，跳过"
fi

# 4. 预下载 Reranker 模型（bge-reranker-v2-gemma，Rerank 榜首）
echo "[3/5] 下载 Reranker 模型 bge-reranker-v2-gemma (~9GB)..."
if [ ! -d "bge-reranker-v2-gemma" ]; then
    HF_ENDPOINT=https://hf-mirror.com huggingface-cli download \
        BAAI/bge-reranker-v2-gemma \
        --local-dir ./bge-reranker-v2-gemma \
        --local-dir-use-symlinks False
else
    echo "  已存在，跳过"
fi

# 5. 预下载摘要生成模型（Qwen2.5-72B，4bit 量化后 ~36GB，绝对最强）
echo "[4/5] 下载摘要模型 Qwen2.5-72B-Instruct (~145GB 原始，运行时 4bit 量化+CPU卸载)..."
if [ ! -d "Qwen2.5-72B-Instruct" ]; then
    HF_ENDPOINT=https://hf-mirror.com huggingface-cli download \
        Qwen/Qwen2.5-72B-Instruct \
        --local-dir ./Qwen2.5-72B-Instruct \
        --local-dir-use-symlinks False
else
    echo "  已存在，跳过"
fi

# 6. 更新 secrets.yaml 使用本地路径（避免重新下载）
echo "[5/5] 更新配置文件使用本地模型路径..."
SECRETS_FILE="$HOME/autodl-tmp/xinwenzaocan/xinwenzaocan-main/config/secrets.yaml"
if [ -f "$SECRETS_FILE" ]; then
    python3 - <<PY
import yaml
from pathlib import Path

secrets_path = Path("$SECRETS_FILE")
data = yaml.safe_load(secrets_path.read_text(encoding="utf-8"))

data.setdefault("models", {})
data["models"]["bge_path"] = "$MODEL_DIR/gte-Qwen2-7B-instruct"
data["models"]["reranker_path"] = "$MODEL_DIR/bge-reranker-v2-gemma"
data["models"]["qwen_path"] = "$MODEL_DIR/Qwen2.5-72B-Instruct"

secrets_path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
print("配置已更新:", data.get("models"))
PY
else
    echo "  警告: secrets.yaml 未找到，请手动配置模型路径"
fi

echo ""
echo "====== 部署完成！======"
echo "模型配置: 32GB 显存终极榜单配置"
echo "  Embedding: Alibaba gte-Qwen2-7B (MTEB 中文 Top3, ~14GB)"
echo "  Reranker: BAAI bge-reranker-v2-gemma (Rerank 榜首, ~9GB)"
echo "  摘要生成: Qwen2.5-72B-Instruct (4bit+CPU卸载, 绝对最强, ~30GB VRAM + CPU)"
echo "总显存占用预估: ~30GB GPU + 部分 CPU RAM"
echo ""
echo "推荐测试命令:"
echo "  cd ~/autodl-tmp/xinwenzaocan/xinwenzaocan-main"
echo "  PYTHONPATH=. python scripts/run_sample_preview.py --window-hours 6 --max-per-source 3 --skip-cos-upload"

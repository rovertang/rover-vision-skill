# Rover Vision Skill · 罗孚视觉

面向 AI Agent 的图片生成与编辑技能，支持通过 OpenAI 兼容的图片 API 实现文生图、照片修复、修色提亮、画风转换、背景替换和多人合照。

## 安装

将仓库下载或克隆到 Agent 的技能目录。例如 Codex：

```bash
git clone https://github.com/rovertang/rover-vision-skill.git ~/.codex/skills/rover-vision-skill
```

在会话中调用 `$rover-vision-skill`，或按 Agent 支持的方式加载 [SKILL.md](SKILL.md)。

## 配置与使用

需要 Python 3.10 或更新版本，以及提供 OpenAI 兼容 Images API 的服务和 API Key。在技能目录下运行：

```bash
python3 scripts/image_api.py configure
python3 scripts/image_api.py models
```

默认配置存放于技能目录之外的 `~/.config/custom-image/.env`，兼容既有 custom-image 配置。API Key 通过隐藏输入配置。

文生图选择服务端支持的模型。图改图当前固定使用 `gpt-image-2.6-sunburst`，需要服务商提供此模型和 `/v1/images/edits` 接口。

```bash
python3 scripts/image_api.py edit --image portrait.jpg \
  --prompt 'Correct the color cast and gently lift the shadows. Preserve the original faces and composition.' \
  --size 1024x1536 --quality high --out restored.png
```

详细配置、参数及多参考图示例见 [API 使用方法](references/api.md)。

## 人像保真与隐私

生成式编辑可能重绘人物五官。蒙版可以限制编辑范围，但无法保证保护区像素完全一致。严格保脸任务可使用技能提供的验证脚本检查保护区。

图片、参考素材和提示词会提交给配置的 API 服务商。请根据素材授权和服务商的数据处理政策选择合适的服务，使用可信 HTTPS 地址，并在本地配置 API Key。
